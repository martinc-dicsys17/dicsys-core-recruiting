"""Aviso por mail al líder cuando un candidato pasa a «Entrevista Líder Dicsys» (PipelineService.cambiar_etapa).

El líder se busca por nombre en recruiting_lideres y el mail va siempre a su email real, en cualquier ambiente (no se aplica
MAIL_DESTINATARIO_PRUEBA). El envío corre en segundo plano, con 2 reintentos, y nunca rompe el cambio de etapa. Los tests usan el
servicio de mail simulado (fake_email): no sale ningún mail real; el hilo se reemplaza por una corrida en el acto y la espera
entre reintentos es cero."""

import uuid
from datetime import datetime

import pytest

from backend.core.config import settings
from backend.modules.recruiting import emails, pipeline_services
from backend.modules.recruiting.models import Candidato, GestionBusqueda, RecruitingLider, Solicitud
from backend.modules.recruiting.pipeline_services import PipelineService
from backend.tests.helpers.auth import auth_headers

pytestmark = pytest.mark.integration

PERMISOS = ["recruiting", "recruiting.oportunidades", "recruiting.gestion_busquedas", "recruiting.candidatos"]
LIDER_EMAIL = "tadeo@dicsys.ai"
PRUEBA = "prueba@dicsys.ai"


@pytest.fixture(autouse=True)
def _en_el_acto(monkeypatch):
    monkeypatch.setattr(PipelineService, "_en_segundo_plano", staticmethod(lambda tarea: tarea()))
    # Seteada a propósito: el aviso al líder tiene que ignorarla
    monkeypatch.setattr(settings, "mail_destinatario_prueba", PRUEBA)
    monkeypatch.setattr(pipeline_services, "ESPERA_REINTENTO_SEGUNDOS", 0)


@pytest.fixture
def empresa(data_factory):
    return data_factory.empresa()


@pytest.fixture
def headers(data_factory, empresa):
    usuario = data_factory.usuario(nombre="Rita", apellido="Recruiter")
    grupo = data_factory.grupo(nombre=f"Recruiting {uuid.uuid4().hex[:6]}")
    data_factory.permisos(grupo, PERMISOS)
    data_factory.asignar_empresa(usuario, empresa)
    data_factory.asignar_grupo(usuario, grupo, empresa)
    return auth_headers(usuario, empresa)


@pytest.fixture
def lider(db_session):
    def crear(email=LIDER_EMAIL):
        nombre = f"Tadeo {uuid.uuid4().hex[:6]}"
        db_session.add(RecruitingLider(nombre=nombre, email=email))
        db_session.commit()
        return nombre

    return crear


@pytest.fixture
def caso(db_session, empresa):
    """Un candidato en Entrevista RRHH de una búsqueda con el líder dado (texto, como lo guarda la búsqueda)."""

    def crear(lider_nombre, etapa="Entrevista RRHH"):
        busqueda = Solicitud(
            empresa_id=empresa.id,
            id_busqueda=f"OP-{uuid.uuid4().hex[:6].upper()}",
            cliente="ACME",
            titulo="Desarrollador Python",
            estado="Abierta",
            vacantes=1,
            lider_nombre=lider_nombre,
        )
        candidato = Candidato(
            empresa_id=empresa.id,
            nombre="Ana",
            apellido="Perez",
            email="ana@example.com",
            telefono="1155550000",
            estado="Activo",
        )
        db_session.add_all([busqueda, candidato])
        db_session.flush()
        db_session.add(
            GestionBusqueda(
                empresa_id=empresa.id,
                oportunidad_id=busqueda.id,
                candidato_id=candidato.id,
                etapa_actual=etapa,
                estado="En proceso",
            )
        )
        db_session.commit()
        return busqueda, candidato

    return crear


def mover(client, headers, caso_, **datos):
    busqueda, candidato = caso_
    return client.put(
        f"/api/v1/recruiting/oportunidades/{busqueda.id}/candidatos/{candidato.id}/etapa", json=datos, headers=headers
    )


A_LIDER = {"etapa_actual": "Entrevista Líder Dicsys", "pretension_salarial_bruta_ars": 1234567}


def test_manda_al_email_real_del_lider_con_los_datos(client, headers, fake_email, lider, caso, monkeypatch):
    # 15:30 UTC son las 12:30 en Argentina
    monkeypatch.setattr(pipeline_services, "utc_now", lambda: datetime(2026, 12, 4, 15, 30))
    nombre = lider()
    # El nombre de la búsqueda no distingue mayúsculas ni espacios
    c = caso(f"  {nombre.upper()} ")

    respuesta = mover(client, headers, c, **A_LIDER, feedback_etapa="Muy buen perfil tecnico")

    assert respuesta.status_code == 200
    [mail] = fake_email.messages
    assert mail["to"] == LIDER_EMAIL  # no la casilla de MAIL_DESTINATARIO_PRUEBA
    assert "[PRUEBA]" not in mail["html"]
    assert mail["subject"] == "Dicsys | Candidato para tu entrevista: Ana Perez – Desarrollador Python"
    html = mail["html"]
    for dato in (
        nombre,
        "ana@example.com",
        "1155550000",
        "ACME",
        "Entrevista RRHH → Entrevista Líder Dicsys",
        "Rita Recruiter",
        "04/12/2026 12:30",
        "$ 1.234.567 ARS",
        "Muy buen perfil tecnico",
        "(hora de Argentina)",
        "Equipo de Talento – Dicsys",
    ):
        assert dato in html, dato
    # El encabezado azul (y el pie) dicen «Dicsys», no «Dicsys Core»
    assert 'letter-spacing:0.3px;">Dicsys</div>' in html
    assert "Dicsys Core" not in html


@pytest.mark.parametrize("ambiente", ["development", "testing", "production"])
def test_en_cualquier_ambiente_va_al_email_del_lider(client, headers, fake_email, lider, caso, monkeypatch, ambiente):
    monkeypatch.setattr(settings, "environment", ambiente)
    c = caso(lider())

    assert mover(client, headers, c, **A_LIDER).status_code == 200

    [mail] = fake_email.messages
    assert mail["to"] == LIDER_EMAIL and "[PRUEBA]" not in mail["html"]


def test_nombre_ambiguo_en_el_catalogo_no_manda(client, db_session, headers, fake_email, caso):
    # El índice único es por lower(nombre): estas dos pasan, pero para la búsqueda son el mismo nombre
    db_session.add_all(
        [
            RecruitingLider(nombre="Tadeo Repetido", email="a@dicsys.ai"),
            RecruitingLider(nombre="tadeo  repetido", email="b@dicsys.ai"),
        ]
    )
    db_session.commit()

    assert mover(client, headers, caso("TADEO REPETIDO"), **A_LIDER).status_code == 200

    assert fake_email.messages == []


def test_reintenta_dos_veces_y_el_tercer_intento_sale(client, headers, fake_email, lider, caso, monkeypatch):
    c = caso(lider())
    original, intentos = fake_email.send, []

    def falla_dos_veces(**kwargs):
        intentos.append(1)
        if len(intentos) < 3:
            raise RuntimeError("SMTP caido")
        return original(**kwargs)

    monkeypatch.setattr(fake_email, "send", falla_dos_veces)

    assert mover(client, headers, c, **A_LIDER).status_code == 200

    assert len(intentos) == 3 and len(fake_email.messages) == 1


def test_sin_feedback_no_muestra_la_caja_de_feedback(client, headers, fake_email, lider, caso):
    c = caso(lider())

    assert mover(client, headers, c, **A_LIDER).status_code == 200

    assert "Feedback de la etapa" not in fake_email.messages[0]["html"]


def test_el_lider_sin_email_no_recibe_nada(client, headers, fake_email, lider, caso):
    for email in (None, "  "):
        c = caso(lider(email=email))
        assert mover(client, headers, c, **A_LIDER).status_code == 200
    assert fake_email.messages == []


def test_sin_lider_asignado_o_fuera_del_catalogo_no_manda(client, headers, fake_email, caso):
    for nombre in (None, "Nadie Conocido"):
        assert mover(client, headers, caso(nombre), **A_LIDER).status_code == 200
    assert fake_email.messages == []


def test_otra_etapa_no_manda(client, headers, fake_email, lider, caso):
    nombre = lider()
    c = caso(nombre, etapa="Candidato")

    assert mover(client, headers, c, etapa_actual="Screening").status_code == 200
    assert mover(client, headers, c, etapa_actual="Entrevista RRHH").status_code == 200
    descartado = mover(client, headers, caso(nombre), etapa_actual="Descartados", motivo_descarte="Otro")

    assert descartado.status_code < 500
    assert fake_email.messages == []


def test_si_la_etapa_no_cambio_no_manda(client, headers, fake_email, lider, caso):
    c = caso(lider(), etapa="Entrevista Líder Dicsys")

    repetido = mover(client, headers, c, **A_LIDER)

    assert repetido.status_code == 400
    assert fake_email.messages == []


def test_si_el_mail_falla_el_cambio_de_etapa_igual_se_guarda(
    client, db_session, headers, fake_email, lider, caso, monkeypatch
):
    c = caso(lider())

    intentos = []

    def falla(**kwargs):
        intentos.append(1)
        raise RuntimeError("SMTP caido")

    monkeypatch.setattr(fake_email, "send", falla)

    respuesta = mover(client, headers, c, **A_LIDER)

    assert len(intentos) == 3  # el intento inicial y los 2 reintentos
    assert respuesta.status_code == 200 and respuesta.json()["etapa_actual"] == "Entrevista Líder Dicsys"
    db_session.expire_all()
    assert (
        db_session.query(GestionBusqueda).filter_by(candidato_id=c[1].id).one().etapa_actual
        == "Entrevista Líder Dicsys"
    )


def test_si_entra_directo_a_la_etapa_tambien_avisa(client, db_session, empresa, headers, fake_email, lider, caso):
    busqueda, _ = caso(lider())
    nuevo = Candidato(empresa_id=empresa.id, nombre="Beto", apellido="Gil", email="beto@example.com", estado="Activo")
    db_session.add(nuevo)
    db_session.commit()

    respuesta = mover(client, headers, (busqueda, nuevo), **A_LIDER)

    assert respuesta.status_code == 200
    [mail] = fake_email.messages
    assert "Sin etapa previa → Entrevista Líder Dicsys" in mail["html"]


def test_si_no_se_puede_lanzar_el_hilo_el_cambio_de_etapa_igual_responde_200(
    client, headers, fake_email, lider, caso, monkeypatch
):
    def sin_hilos(tarea):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(PipelineService, "_en_segundo_plano", staticmethod(sin_hilos))

    respuesta = mover(client, headers, caso(lider()), **A_LIDER)

    assert respuesta.status_code == 200 and respuesta.json()["etapa_actual"] == "Entrevista Líder Dicsys"
    assert fake_email.messages == []


def test_la_plantilla_escapa_todo_lo_que_escribe_un_usuario():
    hostil = "<script>alert(1)</script>"
    html = emails.entrevista_lider(
        lider=hostil,
        nombre=hostil,
        apellido=hostil,
        email=hostil,
        telefono=hostil,
        busqueda=hostil,
        cliente=hostil,
        etapa_anterior=hostil,
        etapa_nueva="Entrevista Líder Dicsys",
        fecha_hora=hostil,
        movido_por=hostil,
        pretension=1234567,
        feedback=hostil,
    )

    assert "<script>" not in html
    assert html.count("&lt;script&gt;alert(1)&lt;/script&gt;") == 11


def test_el_asunto_queda_en_una_sola_linea_y_la_pretension_con_puntos():
    assert emails.asunto_entrevista_lider("Ana\nPerez", "Dev\r\nPython") == (
        "Dicsys | Candidato para tu entrevista: Ana Perez – Dev Python"
    )
    assert emails.pretension_ars(950) == "$ 950 ARS" and emails.pretension_ars(1234567) == "$ 1.234.567 ARS"
