"""Recruiting: motivo de Blacklist del candidato (recruiting_candidatos.motivo_blacklist_id).

Columna nullable con FK a recruiting_motivos_blacklist.id: los candidatos existentes quedan en NULL (nunca fueron
bloqueados), sin UPDATE. ON DELETE RESTRICT: un motivo en uso no se puede borrar del catálogo. La FK lleva el nombre
que PostgreSQL le daría por defecto, explícito para que el downgrade la encuentre.

downgrade borra primero la FK y después la columna, y con ella los motivos asignados.

Revisión: 0009
Anterior: 0008
Fecha: 2026-11-25 14:28:26.544871
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0009'
down_revision: Union[str, Sequence[str], None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FK = 'recruiting_candidatos_motivo_blacklist_id_fkey'


def upgrade() -> None:
    op.add_column('recruiting_candidatos', sa.Column('motivo_blacklist_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        FK, 'recruiting_candidatos', 'recruiting_motivos_blacklist', ['motivo_blacklist_id'], ['id'], ondelete='RESTRICT'
    )


def downgrade() -> None:
    op.drop_constraint(FK, 'recruiting_candidatos', type_='foreignkey')
    op.drop_column('recruiting_candidatos', 'motivo_blacklist_id')
