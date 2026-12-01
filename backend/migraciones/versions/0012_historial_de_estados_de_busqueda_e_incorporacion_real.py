"""Recruiting: historial de estados de las búsquedas y fecha real de incorporación.

Cambio aditivo, sin tocar ni mover datos existentes (no se completa ningún histórico: no hay evidencia de cuándo
cambiaron de estado las búsquedas ni cuándo empezaron a trabajar los ya ingresados, y no se inventa):

- Tabla nueva recruiting_historial_estados_busqueda: cada cambio de estado de una búsqueda (suspensión, reapertura,
  cancelación, cierre), con fecha y hora, usuario y el motivo (categoría cerrada y descripción).
- Cinco columnas nullable en recruiting_gestionBusqueda: la fecha real de incorporación de la postulación, cuándo y quién
  confirmó el ingreso y la última vez que se actualizó la fecha y quién. La fecha y su confirmación van juntas (CHECK).
- Tabla nueva recruiting_historial_incorporaciones: auditoría de cada confirmación o corrección de esa fecha.

Las vacantes de una búsqueda siguen en recruiting_oportunidades.vacantes; las cubiertas son las postulaciones con fecha de
incorporación (nada duplicado que se desincronice).

downgrade borra las dos tablas y las cinco columnas y, con ellas, lo que se haya cargado.

Revisión: 0012
Anterior: 0011
Fecha: 2026-11-30 15:42:36
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0012'
down_revision: Union[str, Sequence[str], None] = '0011'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('recruiting_historial_estados_busqueda',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('empresa_id', sa.UUID(), nullable=False),
    sa.Column('oportunidad_id', sa.UUID(), nullable=False),
    sa.Column('estado_anterior', sa.String(length=50), nullable=True),
    sa.Column('estado_nuevo', sa.String(length=50), nullable=False),
    sa.Column('fecha_cambio', sa.DateTime(), nullable=False),
    sa.Column('usuario_id', sa.UUID(), nullable=True),
    sa.Column('motivo_categoria', sa.String(length=40), nullable=True),
    sa.Column('motivo_descripcion', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("estado_anterior IS NULL OR estado_anterior IN ('Abierta', 'Pre-ingreso', 'Suspendida', 'Ganada', 'Cancelada')", name='ck_recruiting_historial_estados_anterior'),
    sa.CheckConstraint("estado_nuevo IN ('Abierta', 'Pre-ingreso', 'Suspendida', 'Ganada', 'Cancelada')", name='ck_recruiting_historial_estados_nuevo'),
    sa.CheckConstraint("motivo_categoria IS NULL OR motivo_categoria IN ('decision_cliente', 'cambio_prioridades', 'presupuesto', 'cubierta_otro_medio', 'decision_recruiting', 'otros')", name='ck_recruiting_historial_estados_categoria'),
    sa.CheckConstraint('estado_anterior IS NULL OR estado_anterior <> estado_nuevo', name='ck_recruiting_historial_estados_cambia'),
    sa.ForeignKeyConstraint(['empresa_id'], ['core_empresas.id'], ),
    sa.ForeignKeyConstraint(['oportunidad_id'], ['recruiting_oportunidades.id'], ),
    sa.ForeignKeyConstraint(['usuario_id'], ['core_usuarios.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_recruiting_historial_estados_busqueda_cronologia', 'recruiting_historial_estados_busqueda', ['oportunidad_id', 'fecha_cambio'], unique=False)
    op.create_index(op.f('ix_recruiting_historial_estados_busqueda_empresa_id'), 'recruiting_historial_estados_busqueda', ['empresa_id'], unique=False)
    op.create_index(op.f('ix_recruiting_historial_estados_busqueda_usuario_id'), 'recruiting_historial_estados_busqueda', ['usuario_id'], unique=False)
    op.create_table('recruiting_historial_incorporaciones',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('empresa_id', sa.UUID(), nullable=False),
    sa.Column('gestion_id', sa.UUID(), nullable=False),
    sa.Column('fecha_anterior', sa.Date(), nullable=True),
    sa.Column('fecha_nueva', sa.Date(), nullable=False),
    sa.Column('usuario_id', sa.UUID(), nullable=True),
    sa.Column('fecha_modificacion', sa.DateTime(), nullable=False),
    sa.Column('motivo', sa.Text(), nullable=True),
    sa.CheckConstraint('fecha_anterior IS NULL OR fecha_anterior <> fecha_nueva', name='ck_recruiting_historial_incorporaciones_cambia'),
    sa.ForeignKeyConstraint(['empresa_id'], ['core_empresas.id'], ),
    sa.ForeignKeyConstraint(['gestion_id'], ['recruiting_gestionBusqueda.id'], ),
    sa.ForeignKeyConstraint(['usuario_id'], ['core_usuarios.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_recruiting_historial_incorporaciones_cronologia', 'recruiting_historial_incorporaciones', ['gestion_id', 'fecha_modificacion'], unique=False)
    op.create_index(op.f('ix_recruiting_historial_incorporaciones_empresa_id'), 'recruiting_historial_incorporaciones', ['empresa_id'], unique=False)
    op.create_index(op.f('ix_recruiting_historial_incorporaciones_usuario_id'), 'recruiting_historial_incorporaciones', ['usuario_id'], unique=False)
    op.add_column('recruiting_gestionBusqueda', sa.Column('fecha_incorporacion', sa.Date(), nullable=True))
    op.add_column('recruiting_gestionBusqueda', sa.Column('ingreso_confirmado_at', sa.DateTime(), nullable=True))
    op.add_column('recruiting_gestionBusqueda', sa.Column('ingreso_confirmado_por_id', sa.UUID(), nullable=True))
    op.add_column('recruiting_gestionBusqueda', sa.Column('fecha_incorporacion_actualizada_at', sa.DateTime(), nullable=True))
    op.add_column('recruiting_gestionBusqueda', sa.Column('fecha_incorporacion_actualizada_por_id', sa.UUID(), nullable=True))
    op.create_check_constraint('ck_recruiting_gestion_busqueda_incorporacion_confirmada', 'recruiting_gestionBusqueda', '(fecha_incorporacion IS NULL) = (ingreso_confirmado_at IS NULL)')
    op.create_index('idx_recruiting_gestion_busqueda_fecha_incorporacion', 'recruiting_gestionBusqueda', ['empresa_id', 'fecha_incorporacion'], unique=False, postgresql_where=sa.text('fecha_incorporacion IS NOT NULL'))
    op.create_index(op.f('ix_recruiting_gestionBusqueda_fecha_incorporacion_actualizada_por_id'), 'recruiting_gestionBusqueda', ['fecha_incorporacion_actualizada_por_id'], unique=False)
    op.create_index(op.f('ix_recruiting_gestionBusqueda_ingreso_confirmado_por_id'), 'recruiting_gestionBusqueda', ['ingreso_confirmado_por_id'], unique=False)
    op.create_foreign_key('fk_recruiting_gestion_busqueda_ingreso_confirmado_por', 'recruiting_gestionBusqueda', 'core_usuarios', ['ingreso_confirmado_por_id'], ['id'])
    op.create_foreign_key('fk_recruiting_gestion_busqueda_incorporacion_actualizada_por', 'recruiting_gestionBusqueda', 'core_usuarios', ['fecha_incorporacion_actualizada_por_id'], ['id'])


def downgrade() -> None:
    op.drop_constraint('fk_recruiting_gestion_busqueda_incorporacion_actualizada_por', 'recruiting_gestionBusqueda', type_='foreignkey')
    op.drop_constraint('fk_recruiting_gestion_busqueda_ingreso_confirmado_por', 'recruiting_gestionBusqueda', type_='foreignkey')
    op.drop_constraint('ck_recruiting_gestion_busqueda_incorporacion_confirmada', 'recruiting_gestionBusqueda', type_='check')
    op.drop_index(op.f('ix_recruiting_gestionBusqueda_ingreso_confirmado_por_id'), table_name='recruiting_gestionBusqueda')
    op.drop_index(op.f('ix_recruiting_gestionBusqueda_fecha_incorporacion_actualizada_por_id'), table_name='recruiting_gestionBusqueda')
    op.drop_index('idx_recruiting_gestion_busqueda_fecha_incorporacion', table_name='recruiting_gestionBusqueda', postgresql_where=sa.text('fecha_incorporacion IS NOT NULL'))
    op.drop_column('recruiting_gestionBusqueda', 'fecha_incorporacion_actualizada_por_id')
    op.drop_column('recruiting_gestionBusqueda', 'fecha_incorporacion_actualizada_at')
    op.drop_column('recruiting_gestionBusqueda', 'ingreso_confirmado_por_id')
    op.drop_column('recruiting_gestionBusqueda', 'ingreso_confirmado_at')
    op.drop_column('recruiting_gestionBusqueda', 'fecha_incorporacion')
    op.drop_index(op.f('ix_recruiting_historial_incorporaciones_usuario_id'), table_name='recruiting_historial_incorporaciones')
    op.drop_index(op.f('ix_recruiting_historial_incorporaciones_empresa_id'), table_name='recruiting_historial_incorporaciones')
    op.drop_index('idx_recruiting_historial_incorporaciones_cronologia', table_name='recruiting_historial_incorporaciones')
    op.drop_table('recruiting_historial_incorporaciones')
    op.drop_index(op.f('ix_recruiting_historial_estados_busqueda_usuario_id'), table_name='recruiting_historial_estados_busqueda')
    op.drop_index(op.f('ix_recruiting_historial_estados_busqueda_empresa_id'), table_name='recruiting_historial_estados_busqueda')
    op.drop_index('idx_recruiting_historial_estados_busqueda_cronologia', table_name='recruiting_historial_estados_busqueda')
    op.drop_table('recruiting_historial_estados_busqueda')
