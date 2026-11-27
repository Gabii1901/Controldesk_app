#!/usr/bin/env bash
# Atualiza o ControlDesk na VPS.
# Uso (dentro da pasta do projeto na VPS):  bash deploy/deploy.sh
#
# O nome do serviço pode ser trocado sem editar o arquivo:
#   SERVICO=outro-nome bash deploy/deploy.sh
set -euo pipefail

SERVICO="${SERVICO:-controldesk}"
BRANCH="${BRANCH:-main}"

# Sempre roda a partir da raiz do projeto, de onde quer que seja chamado
cd "$(dirname "$0")/.."

echo "==> Baixando atualizações ($BRANCH)"
git fetch origin "$BRANCH"
git pull --ff-only origin "$BRANCH"

echo "==> Ativando ambiente virtual"
if [ ! -d venv ]; then
  python3 -m venv venv
fi
# shellcheck disable=SC1091
source venv/bin/activate

echo "==> Instalando dependências"
pip install -q -r requirements.txt

echo "==> Aplicando migrações do banco"
FLASK_APP=wsgi.py flask db upgrade

echo "==> Reiniciando o serviço $SERVICO"
sudo systemctl restart "$SERVICO"
sleep 2
if systemctl is-active --quiet "$SERVICO"; then
  echo "==> Deploy concluído. Serviço $SERVICO rodando."
else
  echo "!! O serviço $SERVICO não subiu. Últimas linhas do log:"
  sudo journalctl -u "$SERVICO" -n 30 --no-pager
  exit 1
fi
