"""índice em imagens.despesa_id

A tela de Relatórios busca o comprovante de cada despesa com
(SELECT MIN(i.id) FROM imagens i WHERE i.despesa_id = d.id). Sem índice,
o banco varria a tabela de imagens inteira para cada despesa.

Revision ID: d7b2e4a91c05
Revises: c3a1f0d9e7b2
Create Date: 2026-11-27 18:00:00

"""
from alembic import op


revision = 'd7b2e4a91c05'
down_revision = 'c3a1f0d9e7b2'
branch_labels = None
depends_on = None


def upgrade():
    op.create_index('ix_imagens_despesa_id', 'imagens', ['despesa_id'])


def downgrade():
    op.drop_index('ix_imagens_despesa_id', table_name='imagens')
