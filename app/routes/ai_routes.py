from datetime import datetime

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required
from pytz import timezone

from app import db
from app.models import GraficoFixado, Usuario
from app.services.ai_service import (
    AiServiceError,
    _validar_especificacao,
    gerar_especificacao_grafico,
)
from app.services.grafico_service import montar_dados_grafico, relativizar_periodo

ai_bp = Blueprint("ai_bp", __name__)

LIMITE_FIXADOS = 12


def _hoje():
    return datetime.now(timezone("America/Sao_Paulo")).date()


@ai_bp.route("/api/graficos/ia", methods=["POST"])
@login_required
def gerar_grafico_ia():
    dados = request.get_json(silent=True) or {}
    pergunta = (dados.get("pergunta") or "").strip()

    if not pergunta:
        return jsonify({"erro": "Descreva o gráfico que você quer gerar."}), 400

    try:
        spec = gerar_especificacao_grafico(pergunta)
        grafico = montar_dados_grafico(spec)
    except AiServiceError as exc:
        return jsonify({"erro": str(exc)}), 502

    if not grafico["labels"]:
        return jsonify({"erro": "Nenhuma despesa encontrada para esse pedido."}), 200

    # A especificação volta para a tela para o gráfico poder ser fixado no dashboard
    grafico["especificacao"] = spec
    return jsonify(grafico)


@ai_bp.route("/api/graficos/fixados", methods=["POST"])
@login_required
def fixar_grafico():
    if not isinstance(current_user, Usuario):
        return jsonify({"erro": "Apenas a gestão pode fixar gráficos no dashboard."}), 403

    dados = request.get_json(silent=True) or {}
    try:
        # Revalida: a especificação veio do navegador, não confiamos nela às cegas
        spec = _validar_especificacao(dados.get("especificacao") or {})
    except AiServiceError as exc:
        return jsonify({"erro": str(exc)}), 400

    total = GraficoFixado.query.filter_by(usuario_id=current_user.id).count()
    if total >= LIMITE_FIXADOS:
        return jsonify({"erro": f"Limite de {LIMITE_FIXADOS} gráficos fixados atingido. Remova algum no dashboard."}), 400

    grafico = GraficoFixado(
        usuario_id=current_user.id,
        titulo=spec["titulo"],
        pergunta=(dados.get("pergunta") or "").strip()[:255] or None,
        especificacao=relativizar_periodo(spec, _hoje()),
    )
    db.session.add(grafico)
    db.session.commit()
    return jsonify({"id": grafico.id, "mensagem": "Gráfico fixado no dashboard."}), 201


@ai_bp.route("/api/graficos/fixados/<int:grafico_id>", methods=["DELETE"])
@login_required
def remover_grafico_fixado(grafico_id):
    if not isinstance(current_user, Usuario):
        return jsonify({"erro": "Acesso negado."}), 403

    grafico = GraficoFixado.query.filter_by(id=grafico_id, usuario_id=current_user.id).first()
    if not grafico:
        return jsonify({"erro": "Gráfico não encontrado."}), 404

    db.session.delete(grafico)
    db.session.commit()
    return jsonify({"mensagem": "Gráfico removido do dashboard."})
