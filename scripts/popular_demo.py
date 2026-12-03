"""
Recria o banco da DEMONSTRAÇÃO (teste.controldesk.app.br) com dados fictícios.

ATENÇÃO: APAGA TODOS OS DADOS do banco configurado no .env e todos os
comprovantes da pasta de uploads desta instalação, e cria tudo de novo.
Por segurança, o script só roda quando:
  - o .env tem DEMO_INSTANCIA=1, e
  - o nome do banco em DATABASE_URL contém "demo".
Assim ele nunca roda por engano na instalação de produção.

Variáveis no .env da demonstração:
  DEMO_INSTANCIA=1
  DEMO_SENHA=<senha dos logins de teste>   (obrigatória)

Logins criados:
  Gestor:      CPF 12345678900
  Colaborador: CPF 987.654.321-00
  (os dois com a senha DEMO_SENHA)

Uso (na pasta da demonstração):
  venv/bin/python scripts/popular_demo.py
"""
import os
import random
import sys
import unicodedata
from datetime import datetime, timedelta

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)  # as pastas de upload do app são relativas à raiz do projeto

from dotenv import load_dotenv

load_dotenv()

from sqlalchemy import text
from sqlalchemy.engine import make_url

CPF_GESTOR = "12345678900"
CPF_COLABORADOR = "987.654.321-00"


def _checar_seguranca():
    if os.getenv("DEMO_INSTANCIA") != "1":
        sys.exit("ABORTADO: DEMO_INSTANCIA=1 não está no .env. Este script só roda na demonstração.")
    banco = make_url(os.getenv("DATABASE_URL", "")).database or ""
    if "demo" not in banco.lower():
        sys.exit(f"ABORTADO: o banco {banco!r} não parece ser o da demonstração (o nome precisa conter 'demo').")
    senha = os.getenv("DEMO_SENHA", "")
    if len(senha) < 6:
        sys.exit("ABORTADO: defina DEMO_SENHA (mínimo 6 caracteres) no .env.")
    return senha


SENHA = _checar_seguranca()

from flask_migrate import stamp
from PIL import Image, ImageDraw, ImageFont
from pytz import timezone

from app import create_app, db
from app.models import Colaborador, Despesa, Empresa, GraficoFixado, Imagem, Projeto, Usuario
from app.routes.despesa_routes import COMPROVANTES_DIR, TMP_DIR
from app.services.ai_service import _validar_especificacao
from app.services.grafico_service import relativizar_periodo

FUSO = timezone("America/Sao_Paulo")
rnd = random.Random(2026)  # mesmos dados toda vez que o banco é recriado

EMPRESAS = [
    ("Construtora Horizonte Ltda", "12.345.678/0001-90", "Av. Getúlio Vargas, 1500 - Chapecó/SC"),
    ("Vale Verde Engenharia S.A.", "23.456.789/0001-01", "Rua Marechal Deodoro, 820 - Joaçaba/SC"),
    ("Pinheiral Obras e Serviços Ltda", "34.567.890/0001-12", "Rua XV de Novembro, 310 - Xanxerê/SC"),
    ("Serra Alta Infraestrutura Ltda", "45.678.901/0001-23", "Av. Brasil, 2210 - Concórdia/SC"),
]

# (nome, local, índice da empresa, status)
PROJETOS = [
    ("Residencial Bela Vista", "Chapecó - SC", 0, "EM ANDAMENTO"),
    ("Galpão Logístico Norte", "Chapecó - SC", 0, "EM ANDAMENTO"),
    ("Ponte Rio do Peixe", "Joaçaba - SC", 1, "EM ANDAMENTO"),
    ("Pavimentação SC-135", "Videira - SC", 1, "CONCLUÍDO"),
    ("Escola Municipal Centro", "Xanxerê - SC", 2, "EM ANDAMENTO"),
    ("Reforma Hospital Regional", "Xanxerê - SC", 2, "EM ANDAMENTO"),
    ("Rede de Esgoto Bairro Sul", "Concórdia - SC", 3, "EM ANDAMENTO"),
    ("Duplicação Acesso Leste", "Concórdia - SC", 3, "CONCLUÍDO"),
]

# (nome, cartão, índice da empresa, índices dos projetos, ativo)
COLABORADORES = [
    ("Mariana Costa", "4821", 0, [0, 1], True),
    ("Rafael Antunes", "3307", 0, [0], True),
    ("Juliana Ferreira", "5914", 1, [2, 3], True),
    ("Carlos Eduardo Lima", "7720", 1, [2], True),
    ("Patrícia Moraes", "1186", 2, [4, 5], True),
    ("Lucas Bertoldi", "6643", 2, [5], True),
    ("Fernanda Rocha", "2459", 3, [6, 7], True),
    ("Thiago Mendes", "8032", 3, [6], False),
]

# (descrição, complemento, faixa de valor, locais possíveis)
TIPOS_DESPESA = [
    ("Almoço", "Almoço durante visita à obra", (28, 85),
     ["Restaurante Sabor da Serra", "Churrascaria Gaúcha", "Restaurante Bom Prato"]),
    ("Jantar", "Jantar em viagem a trabalho", (40, 130),
     ["Restaurante Vila Italiana", "Pizzaria Forno a Lenha", "Restaurante Estação"]),
    ("Combustível", "Abastecimento do veículo da obra", (150, 420),
     ["Posto Ipiranga Centro", "Posto Shell Rodovia", "Posto BR Trevo"]),
    ("Hospedagem", "Diária de hotel em viagem", (160, 390),
     ["Hotel Itaimbé", "Hotel Rota do Sol", "Pousada Recanto"]),
    ("Pedágio", "Pedágio no trajeto até a obra", (8, 28),
     ["Praça de Pedágio BR-282", "Praça de Pedágio BR-153"]),
    ("Estacionamento", "Estacionamento em reunião com cliente", (10, 45),
     ["Estapar Centro", "Estacionamento Central"]),
    ("Material de obra", "Compra emergencial de material", (60, 950),
     ["Casa do Construtor", "Madeireira Oeste", "Ferragem Progresso"]),
    ("Ferramentas", "Reposição de ferramentas", (80, 620),
     ["Ferramentas Gerais", "Loja do Eletricista"]),
]
PESOS_TIPOS = [30, 12, 22, 8, 10, 6, 8, 4]

MESES_DE_HISTORICO = 8
DESPESAS_POR_MES = (28, 42)
CHANCE_COMPROVANTE = 0.85


def _sem_acento(texto):
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")


# Fontes com acentos: DejaVu (Ubuntu) ou Arial (Windows). Sem nenhuma, usa a padrão sem acentos.
_FONTES_TTF = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "C:/Windows/Fonts/arial.ttf",
]
_TTF = next((f for f in _FONTES_TTF if os.path.exists(f)), None)


def _fonte(tamanho):
    if _TTF:
        return ImageFont.truetype(_TTF, tamanho)
    try:
        return ImageFont.load_default(size=tamanho)
    except TypeError:  # Pillow antigo
        return ImageFont.load_default()


def _gerar_comprovante(caminho, despesa, cnpj_local):
    """Desenha um cupom fiscal fictício em JPEG."""
    img = Image.new("RGB", (480, 520), (252, 251, 247))
    d = ImageDraw.Draw(img)
    f_titulo, f_texto, f_total = _fonte(22), _fonte(16), _fonte(24)
    t = (lambda s: s) if _TTF else _sem_acento

    y = 34
    d.text((240, y), t(despesa.local), font=f_titulo, fill=(30, 30, 30), anchor="mm"); y += 30
    d.text((240, y), f"CNPJ {cnpj_local}", font=f_texto, fill=(80, 80, 80), anchor="mm"); y += 22
    d.text((240, y), t(despesa.cidade), font=f_texto, fill=(80, 80, 80), anchor="mm"); y += 30
    d.line((30, y, 450, y), fill=(160, 160, 160), width=1); y += 22
    d.text((240, y), t("CUPOM FISCAL - DOCUMENTO FICTÍCIO"), font=f_texto, fill=(30, 30, 30), anchor="mm"); y += 30
    d.text((40, y), t(f"Nº {despesa.numero_documento}"), font=f_texto, fill=(30, 30, 30)); y += 24
    d.text((40, y), despesa.data_registro.strftime("Data: %d/%m/%Y %H:%M"), font=f_texto, fill=(30, 30, 30)); y += 40
    d.text((40, y), t(despesa.descricao), font=f_texto, fill=(30, 30, 30))
    d.text((440, y), _brl(despesa.valor), font=f_texto, fill=(30, 30, 30), anchor="ra"); y += 40
    d.line((30, y, 450, y), fill=(160, 160, 160), width=1); y += 22
    d.text((40, y), "TOTAL", font=f_total, fill=(20, 20, 20))
    d.text((440, y), _brl(despesa.valor), font=f_total, fill=(20, 20, 20), anchor="ra"); y += 50
    d.text((40, y), t(f"Cartão final {despesa.num_cartao}"), font=f_texto, fill=(80, 80, 80)); y += 70
    d.text((240, y), t("ControlDesk - ambiente de demonstração"), font=f_texto, fill=(140, 140, 140), anchor="mm")
    img.save(caminho, "JPEG", quality=70)


def _brl(valor):
    return f"R$ {float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _limpar_pasta(pasta):
    os.makedirs(pasta, exist_ok=True)
    for nome in os.listdir(pasta):
        caminho = os.path.join(pasta, nome)
        if os.path.isfile(caminho):
            os.remove(caminho)


def main():
    app = create_app()
    with app.app_context():
        print("Apagando o banco da demonstração...")
        db.drop_all()
        db.session.execute(text("DROP TABLE IF EXISTS alembic_version"))
        db.session.commit()
        db.create_all()
        stamp(directory=os.path.join(RAIZ, "migrations"))  # marca o banco como atualizado
        try:
            db.session.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
            db.session.commit()
        except Exception:
            db.session.rollback()
            print("AVISO: não consegui criar a extensão unaccent (crie como superusuário). "
                  "Os gráficos com IA que filtram por nome dependem dela.")

        _limpar_pasta(COMPROVANTES_DIR)
        _limpar_pasta(TMP_DIR)

        gestor = Usuario(nome="Banca Avaliadora", cpf=CPF_GESTOR)
        gestor.set_password(SENHA)
        db.session.add(gestor)

        empresas = [Empresa(razao_social=n, cnpj=c, endereco=e) for n, c, e in EMPRESAS]
        db.session.add_all(empresas)
        db.session.flush()

        projetos = [Projeto(nome=n, local=l, empresa_id=empresas[e].id, status=s) for n, l, e, s in PROJETOS]
        db.session.add_all(projetos)
        db.session.flush()

        colaboradores = []
        for i, (nome, cartao, e, projs, ativo) in enumerate(COLABORADORES):
            cpf = CPF_COLABORADOR if i == 0 else f"{rnd.randint(100, 999)}.{rnd.randint(100, 999)}.{rnd.randint(100, 999)}-{rnd.randint(10, 99)}"
            c = Colaborador(nome=nome, cpf=cpf, numero_cartao=cartao, empresa_id=empresas[e].id, ativo=ativo)
            c.set_password(SENHA if i == 0 else f"inativo-{rnd.random()}")
            c.projetos = [projetos[p] for p in projs]
            colaboradores.append((c, empresas[e], [projetos[p] for p in projs]))
            db.session.add(c)
        db.session.flush()

        print("Criando despesas e comprovantes...")
        agora = datetime.now(FUSO)
        inicio = (agora.replace(day=1) - timedelta(days=31 * (MESES_DE_HISTORICO - 1))).replace(
            day=1, hour=0, minute=0, second=0, microsecond=0)
        cnpjs_locais = {}
        total_despesas = total_comprovantes = 0

        cursor = inicio
        while cursor <= agora:
            fim_mes = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
            limite = min(fim_mes, agora)
            dias_no_mes = max(1, (limite - cursor).days)
            qtd = rnd.randint(*DESPESAS_POR_MES)
            if limite == agora:  # mês atual: proporcional aos dias já passados
                qtd = max(3, qtd * dias_no_mes // 30)

            for _ in range(qtd):
                c, empresa, projs = rnd.choice(colaboradores)
                desc, compl, (vmin, vmax), locais = rnd.choices(TIPOS_DESPESA, weights=PESOS_TIPOS)[0]
                local = rnd.choice(locais)
                cnpj_local = cnpjs_locais.setdefault(
                    local, f"{rnd.randint(10, 99)}.{rnd.randint(100, 999)}.{rnd.randint(100, 999)}/0001-{rnd.randint(10, 99)}")
                quando = cursor + timedelta(days=rnd.randrange(dias_no_mes), hours=rnd.randint(7, 20), minutes=rnd.randint(0, 59))
                while quando > agora:  # não cria despesa no futuro: joga para o dia anterior
                    quando -= timedelta(days=1)
                projeto = rnd.choice(projs)
                despesa = Despesa(
                    cidade=projeto.local.split(" - ")[0],
                    local=local,
                    numero_documento=str(rnd.randint(10000, 999999)),
                    descricao=desc,
                    valor=round(rnd.uniform(vmin, vmax), 2),
                    complemento=compl,
                    nome_colaborador=c.nome,
                    cnpj_cpf_local=cnpj_local,
                    nome_empresa=empresa.razao_social,
                    num_cartao=c.numero_cartao,
                    nome_projeto=projeto.nome,
                    data_registro=quando,
                )
                db.session.add(despesa)
                db.session.flush()
                total_despesas += 1

                if rnd.random() < CHANCE_COMPROVANTE:
                    nome_arquivo = f"{_sem_acento(c.nome).lower().replace(' ', '_')}_despesa{despesa.id}_{quando:%Y%m%d_%H%M%S}.jpg"
                    _gerar_comprovante(os.path.join(COMPROVANTES_DIR, nome_arquivo), despesa, cnpj_local)
                    db.session.add(Imagem(despesa_id=despesa.id, nome_arquivo=nome_arquivo,
                                          caminho=nome_arquivo, data_upload=quando))
                    total_comprovantes += 1
            cursor = fim_mes

        # Dois gráficos já fixados no dashboard, para mostrar o recurso
        hoje = agora.date()
        for titulo, tipo, agrupar, data_inicio in [
            ("Gastos por projeto nos últimos 90 dias", "barra", "projeto", hoje - timedelta(days=90)),
            ("Evolução dos gastos neste ano", "linha", "mes", hoje.replace(month=1, day=1)),
        ]:
            spec = _validar_especificacao({
                "tipo_grafico": tipo, "titulo": titulo, "agrupar_por": agrupar, "metrica": "soma_valor",
                "top_n": 10, "filtros": {"data_inicio": data_inicio.isoformat(), "data_fim": hoje.isoformat()},
            })
            db.session.add(GraficoFixado(usuario_id=gestor.id, titulo=titulo,
                                         pergunta=titulo, especificacao=relativizar_periodo(spec, hoje)))

        db.session.commit()
        print(f"Pronto: {len(empresas)} empresas, {len(projetos)} projetos, {len(colaboradores)} colaboradores, "
              f"{total_despesas} despesas, {total_comprovantes} comprovantes.")
        print(f"Logins: gestor CPF {CPF_GESTOR} | colaborador CPF {CPF_COLABORADOR} (senha: DEMO_SENHA do .env)")


if __name__ == "__main__":
    main()
