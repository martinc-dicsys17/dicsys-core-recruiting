"""Recruiting: email del líder (recruiting_lideres).

Una columna nullable, sin default de servidor: los líderes existentes quedan con email NULL, sin UPDATE.

downgrade borra la columna y, con ella, los emails cargados.

Revisión: 0013
Anterior: 0012
Fecha: 2026-12-04 12:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0013'
down_revision: Union[str, Sequence[str], None] = '0012'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('recruiting_lideres', sa.Column('email', sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column('recruiting_lideres', 'email')
