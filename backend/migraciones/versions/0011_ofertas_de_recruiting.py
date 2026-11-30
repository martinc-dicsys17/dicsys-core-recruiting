"""Recruiting: registro de ofertas laborales (tabla nueva recruiting_ofertas).

Cambio aditivo: crea una tabla y sus índices, sin tocar tablas ni datos existentes y sin cargar ofertas históricas (el
sistema no tiene evidencia de ellas: las postulaciones que llegaron a la etapa Oferta quedan como información
histórica no verificable). Una oferta pertenece a una postulación (búsqueda + candidato); una postulación puede tener
varias, pero solo una Pendiente a la vez (índice único parcial). Los CHECK son a mano: autogenerate no los compara.

downgrade borra la tabla y, con ella, las ofertas cargadas.

Revisión: 0011
Anterior: 0010
Fecha: 2026-11-30 12:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '0011'
down_revision: Union[str, Sequence[str], None] = '0010'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'recruiting_ofertas',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('empresa_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('oportunidad_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('candidato_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('fecha_envio', sa.Date(), nullable=False),
        sa.Column('estado', sa.String(length=20), server_default='Pendiente', nullable=False),
        sa.Column('fecha_respuesta', sa.Date(), nullable=True),
        sa.Column('registrado_por', sa.String(length=255), nullable=True),
        sa.Column('updated_by', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(), nullable=True),
        sa.CheckConstraint("estado IN ('Pendiente', 'Aceptada', 'Rechazada')", name='ck_recruiting_ofertas_estado'),
        sa.CheckConstraint(
            'fecha_respuesta IS NULL OR fecha_respuesta >= fecha_envio', name='ck_recruiting_ofertas_fechas'
        ),
        sa.CheckConstraint(
            "(estado = 'Pendiente') = (fecha_respuesta IS NULL)", name='ck_recruiting_ofertas_respuesta_coherente'
        ),
        sa.ForeignKeyConstraint(['candidato_id'], ['recruiting_candidatos.id']),
        sa.ForeignKeyConstraint(['empresa_id'], ['core_empresas.id']),
        sa.ForeignKeyConstraint(['oportunidad_id'], ['recruiting_oportunidades.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_recruiting_ofertas_candidato_id'), 'recruiting_ofertas', ['candidato_id'], unique=False)
    op.create_index(op.f('ix_recruiting_ofertas_empresa_id'), 'recruiting_ofertas', ['empresa_id'], unique=False)
    op.create_index(op.f('ix_recruiting_ofertas_oportunidad_id'), 'recruiting_ofertas', ['oportunidad_id'], unique=False)
    op.create_index(
        'idx_recruiting_ofertas_postulacion', 'recruiting_ofertas', ['oportunidad_id', 'candidato_id'], unique=False
    )
    op.create_index(
        'uq_recruiting_oferta_pendiente',
        'recruiting_ofertas',
        ['oportunidad_id', 'candidato_id'],
        unique=True,
        postgresql_where=sa.text("estado = 'Pendiente' AND deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index('uq_recruiting_oferta_pendiente', table_name='recruiting_ofertas', postgresql_where=sa.text("estado = 'Pendiente' AND deleted_at IS NULL"))
    op.drop_index('idx_recruiting_ofertas_postulacion', table_name='recruiting_ofertas')
    op.drop_index(op.f('ix_recruiting_ofertas_oportunidad_id'), table_name='recruiting_ofertas')
    op.drop_index(op.f('ix_recruiting_ofertas_empresa_id'), table_name='recruiting_ofertas')
    op.drop_index(op.f('ix_recruiting_ofertas_candidato_id'), table_name='recruiting_ofertas')
    op.drop_table('recruiting_ofertas')
