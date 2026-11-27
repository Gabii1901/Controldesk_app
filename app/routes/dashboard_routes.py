from datetime import datetime

from flask import Blueprint, render_template
from flask import current_app
from flask_login import current_user, login_required
from pytz import timezone
from sqlalchemy import func

from app import db
from app.models import Despesa, Colaborador, GraficoFixado, Projeto, Usuario
from app.services.grafico_service import descrever_periodo, montar_dados_grafico, resolver_periodo

dashboard_bp = Blueprint("dashboard_bp", __name__)

MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


def _ultimos_meses(qtd, hoje):
    """Lista de (ano, mes) dos últimos `qtd` meses, do mais antigo ao atual."""
    ano, mes = hoje.year, hoje.month
    meses = []
    for _ in range(qtd):
        meses.append((ano, mes))
        mes -= 1
        if mes == 0:
            mes, ano = 12, ano - 1
    return list(reversed(meses))


@dashboard_bp.route("/dashboard")
@login_required
def dashboard():
    hoje = datetime.now(timezone("America/Sao_Paulo"))
    meses = _ultimos_meses(6, hoje)
    inicio_periodo = datetime(meses[0][0], meses[0][1], 1, tzinfo=hoje.tzinfo)
    inicio_mes = datetime(hoje.year, hoje.month, 1, tzinfo=hoje.tzinfo)

    ano_col = func.extract("year", Despesa.data_registro)
    mes_col = func.extract("month", Despesa.data_registro)

    # Gastos por mês (últimos 6 meses)
    por_mes = dict(
        ((int(a), int(m)), float(v or 0))
        for a, m, v in db.session.query(ano_col, mes_col, func.sum(Despesa.valor))
        .filter(Despesa.data_registro >= inicio_periodo)
        .group_by(ano_col, mes_col)
        .all()
    )
    grafico_mensal = {
        "labels": [f"{MESES[m - 1]}/{str(a)[2:]}" for a, m in meses],
        "valores": [por_mes.get((a, m), 0) for a, m in meses],
    }

    def top(coluna, limite):
        linhas = (
            db.session.query(coluna, func.sum(Despesa.valor))
            .filter(Despesa.data_registro >= inicio_periodo)
            .group_by(coluna)
            .order_by(func.sum(Despesa.valor).desc())
            .limit(limite)
            .all()
        )
        return {
            "labels": [nome or "Não informado" for nome, _ in linhas],
            "valores": [float(v or 0) for _, v in linhas],
        }

    grafico_empresa = top(Despesa.nome_empresa, 6)
    grafico_projeto = top(Despesa.nome_projeto, 8)

    total_mes, qtd_mes = (
        db.session.query(func.coalesce(func.sum(Despesa.valor), 0), func.count(Despesa.id))
        .filter(Despesa.data_registro >= inicio_mes)
        .one()
    )

    indicadores = {
        "total_mes": float(total_mes),
        "qtd_mes": qtd_mes,
        "colaboradores_ativos": Colaborador.query.filter_by(ativo=True).count(),
        "projetos_andamento": Projeto.query.filter_by(status="EM ANDAMENTO").count(),
        "mes_atual": f"{MESES[hoje.month - 1]}/{hoje.year}",
    }

    return render_template(
        "dashboard.html",
        graficos_fixados=_graficos_fixados(hoje.date()),
        indicadores=indicadores,
        grafico_mensal=grafico_mensal,
        grafico_empresa=grafico_empresa,
        grafico_projeto=grafico_projeto,
    )


def _graficos_fixados(hoje):
    """Recalcula cada gráfico fixado com os dados atuais do banco."""
    if not isinstance(current_user, Usuario):
        return []

    fixados = (
        GraficoFixado.query.filter_by(usuario_id=current_user.id)
        .order_by(GraficoFixado.criado_em)
        .all()
    )
    resultado = []
    for g in fixados:
        item = {"id": g.id, "titulo": g.titulo, "pergunta": g.pergunta,
                "periodo": descrever_periodo(g.especificacao)}
        try:
            item["dados"] = montar_dados_grafico(resolver_periodo(g.especificacao, hoje))
        except Exception:  # um gráfico com problema não pode derrubar o dashboard
            current_app.logger.exception("Falha ao montar gráfico fixado %s", g.id)
            db.session.rollback()
            item["dados"] = None
        resultado.append(item)
    return resultado
