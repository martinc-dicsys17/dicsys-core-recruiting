"""Recruiting: disponibilidad y observaciones del candidato (recruiting_candidatos).

Dos columnas nullable, sin default de servidor: los candidatos existentes quedan en NULL, sin UPDATE (la interfaz los
sigue mostrando como hasta ahora: disponibilidad «Inmediata» y observaciones vacías). Los valores de disponibilidad son
los del formulario de alta y edición («Inmediata», «2 semanas», «1 mes», «A convenir»), sin tildes.

downgrade borra las dos columnas y, con ellas, lo cargado.

Revisión: 0010
Anterior: 0009
Fecha: 2026-11-25 18:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0010'
down_revision: Union[str, Sequence[str], None] = '0009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('recruiting_candidatos', sa.Column('disponibilidad', sa.String(length=50), nullable=True))
    op.add_column('recruiting_candidatos', sa.Column('observaciones', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('recruiting_candidatos', 'observaciones')
    op.drop_column('recruiting_candidatos', 'disponibilidad')
