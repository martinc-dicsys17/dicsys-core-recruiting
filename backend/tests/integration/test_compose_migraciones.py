"""El compose deja el esquema al día sin pasos manuales: el servicio `migraciones` aplica `alembic upgrade head` y el backend
(y el scheduler) no arrancan hasta que termina bien. Así, quien hace git pull y levanta Docker recibe las tablas y columnas
de las revisiones nuevas sin crear nada a mano, y la fuente de verdad del esquema es el repositorio.

Se prueba el compose de producción/desarrollo (docker-compose.yml; en el contenedor de tests lo monta
docker-compose.test.yml). El del stack E2E tiene su propio servicio con el mismo comando."""

import re
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.integration

RAIZ_REPO = Path(__file__).resolve().parents[3]
COMPOSE = RAIZ_REPO / "docker-compose.yml"
SERVICIOS_QUE_ESPERAN_A_LAS_MIGRACIONES = ("backend", "scheduler")


@pytest.fixture(scope="module")
def compose() -> dict:
    if not COMPOSE.exists():
        pytest.fail(f"No se encontró {COMPOSE}: montarlo en el contenedor de tests (docker-compose.test.yml)")
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]


def _comando(servicio: dict) -> list[str]:
    """El comando que el compose le fija al servicio (vacío si usa el de su imagen)."""
    cmd = servicio.get("command", [])
    return cmd.split() if isinstance(cmd, str) else list(cmd)


def test_las_migraciones_corren_alembic_upgrade_head_una_vez_por_up(compose):
    migraciones = compose["migraciones"]
    assert _comando(migraciones) == ["alembic", "upgrade", "head"]
    assert migraciones["restart"] == "no"  # un trabajo de una sola vez, no un servicio que se reinicia
    assert migraciones["depends_on"]["postgresql"]["condition"] == "service_healthy"


def test_las_migraciones_usan_la_imagen_del_backend_y_su_misma_base(compose):
    migraciones, backend = compose["migraciones"], compose["backend"]
    assert migraciones["build"]["dockerfile"] == backend["build"]["dockerfile"]
    assert migraciones["environment"]["DATABASE_URL"] == backend["environment"]["DATABASE_URL"]


@pytest.mark.parametrize("nombre", SERVICIOS_QUE_ESPERAN_A_LAS_MIGRACIONES)
def test_el_backend_y_el_scheduler_esperan_a_que_las_migraciones_terminen_bien(compose, nombre):
    assert compose[nombre]["depends_on"]["migraciones"]["condition"] == "service_completed_successfully"


def test_el_backend_no_migra_por_su_cuenta(compose):
    """El esquema lo cambia solo el servicio de migraciones, nunca el arranque del backend."""
    for nombre in SERVICIOS_QUE_ESPERAN_A_LAS_MIGRACIONES:
        comando = " ".join(_comando(compose[nombre]))
        assert "alembic" not in comando


def test_nada_del_compose_corre_migraciones_destructivas_ni_borra_datos(compose):
    for nombre, servicio in compose.items():
        comando = " ".join(_comando(servicio))
        assert not re.search(r"alembic\s+downgrade|drop\s+(table|database|schema)|down\s+-v|volume\s+rm", comando, re.I), nombre
