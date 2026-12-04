"""GET /recruiting/oportunidades/{id}/aviso-lider: a quién se le avisa al pasar a «Entrevista Líder Dicsys».

Es la misma búsqueda de líder que usa el mail (PipelineService._email_del_lider); acá se prueba el motivo que ve la UI."""

import uuid

import pytest

from backend.modules.recruiting.models import RecruitingLider, Solicitud
from backend.tests.helpers.auth import auth_headers

pytestmark = pytest.mark.integration

PERMISOS = ["recruiting", "recruiting.oportunidades", "recruiting.gestion_busquedas"]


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
def busqueda(db_session, empresa):
    def crear(lider_nombre, empresa_id=None):
        b = Solicitud(
            empresa_id=empresa_id or empresa.id,
            id_busqueda=f"OP-{uuid.uuid4().hex[:6].upper()}",
            cliente="ACME",
            titulo="Desarrollador Python",
            estado="Abierta",
            vacantes=1,
            lider_nombre=lider_nombre,
        )
        db_session.add(b)
        db_session.commit()
        return b

    return crear


def consultar(client, headers, b):
    return client.get(f"/api/v1/recruiting/oportunidades/{b.id}/aviso-lider", headers=headers)


def test_lider_con_email(client, db_session, headers, busqueda):
    nombre = f"Tadeo {uuid.uuid4().hex[:6]}"
    db_session.add(RecruitingLider(nombre=nombre, email="tadeo@dicsys.ai"))
    db_session.commit()

    r = consultar(client, headers, busqueda(nombre.upper()))

    assert r.status_code == 200
    assert r.json() == {"estado": "con_email", "lider_nombre": nombre, "lider_email": "tadeo@dicsys.ai"}


def test_lider_sin_email(client, db_session, headers, busqueda):
    nombre = f"Sin Mail {uuid.uuid4().hex[:6]}"
    db_session.add(RecruitingLider(nombre=nombre, email=None))
    db_session.commit()

    r = consultar(client, headers, busqueda(nombre))

    assert r.json() == {"estado": "sin_email", "lider_nombre": nombre, "lider_email": None}


def test_nombre_ambiguo(client, db_session, headers, busqueda):
    db_session.add_all(
        [
            RecruitingLider(nombre="Tadeo Repetido", email="a@dicsys.ai"),
            RecruitingLider(nombre="tadeo  repetido", email="b@dicsys.ai"),
        ]
    )
    db_session.commit()

    r = consultar(client, headers, busqueda("TADEO REPETIDO"))

    assert r.json() == {"estado": "ambiguo", "lider_nombre": "TADEO REPETIDO", "lider_email": None}


@pytest.mark.parametrize("nombre", [None, "", "   "])
def test_sin_lider_asignado(client, headers, busqueda, nombre):
    r = consultar(client, headers, busqueda(nombre))

    assert r.status_code == 200
    assert r.json() == {"estado": "sin_lider", "lider_nombre": None, "lider_email": None}


def test_nombre_que_no_esta_en_el_catalogo(client, headers, busqueda):
    r = consultar(client, headers, busqueda("Nadie Del Catalogo"))

    assert r.status_code == 200
    assert r.json() == {"estado": "no_en_catalogo", "lider_nombre": "Nadie Del Catalogo", "lider_email": None}


def test_busqueda_de_otra_empresa_da_404(client, data_factory, headers, busqueda):
    otra = data_factory.empresa()

    assert consultar(client, headers, busqueda("X", empresa_id=otra.id)).status_code == 404


def test_el_grupo_externos_no_ve_al_lider(client, db_session, data_factory, empresa, busqueda):
    nombre = f"Tadeo {uuid.uuid4().hex[:6]}"
    db_session.add(RecruitingLider(nombre=nombre, email="tadeo@dicsys.ai"))
    db_session.commit()
    externo = data_factory.usuario(nombre="Ext", apellido="Erno")
    grupo = data_factory.grupo(nombre="EXTERNOS")
    data_factory.permisos(grupo, PERMISOS)
    data_factory.asignar_empresa(externo, empresa)
    data_factory.asignar_grupo(externo, grupo, empresa)
    b = busqueda(nombre)
    b.externo_id = externo.id
    db_session.commit()

    r = consultar(client, auth_headers(externo, empresa), b)

    assert r.status_code == 403
    assert "tadeo@dicsys.ai" not in r.text


def test_sin_permiso_de_pipeline_da_403(client, data_factory, empresa, busqueda):
    usuario = data_factory.usuario(nombre="Sin", apellido="Permiso")
    grupo = data_factory.grupo(nombre=f"Poco {uuid.uuid4().hex[:6]}")
    data_factory.permisos(grupo, ["recruiting", "recruiting.oportunidades"])
    data_factory.asignar_empresa(usuario, empresa)
    data_factory.asignar_grupo(usuario, grupo, empresa)

    r = consultar(client, auth_headers(usuario, empresa), busqueda("X"))

    assert r.status_code == 403
