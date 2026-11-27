"""adiciona graficos_fixados

Revision ID: c3a1f0d9e7b2
Revises: b5935ffabaa0
Create Date: 2026-11-27 10:00:00

"""
from alembic import op
import sqlalchemy as sa


revision = 'c3a1f0d9e7b2'
down_revision = 'b5935ffabaa0'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'graficos_fixados',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('titulo', sa.String(length=120), nullable=False),
        sa.Column('pergunta', sa.String(length=255), nullable=True),
        sa.Column('especificacao', sa.JSON(), nullable=False),
        sa.Column('criado_em', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_graficos_fixados_usuario_id', 'graficos_fixados', ['usuario_id'])


def downgrade():
    op.drop_index('ix_graficos_fixados_usuario_id', table_name='graficos_fixados')
    op.drop_table('graficos_fixados')
