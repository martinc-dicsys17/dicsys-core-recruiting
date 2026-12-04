"""ABM de líderes en Parámetros de Recruiting (/api/v1/recruiting/parametros/lideres): el email es opcional, se valida su
formato y se guarda sin espacios y en minúsculas. El combo de Nueva oportunidad (/recruiting/lideres) no lo expone."""

import uuid

import pytest

from backend.modules.recruiting.models import RecruitingLider
from backend.tests.helpers.auth import auth_headers

pytestmark = pytest.mark.integration

URL = "/api/v1/recruiting/parametros/lideres"
PERMISOS = ["recruiting", "recruiting.parametros"]


@pytest.fixture
def cabeceras(data_factory):
    empresa = data_factory.empresa()
    usuario = data_factory.usuario()
    grupo = data_factory.grupo(nombre=f"Recruiting {uuid.uuid4().hex[:6]}")
    data_factory.permisos(grupo, PERMISOS)
    data_factory.asignar_empresa(usuario, empresa)
    data_factory.asignar_grupo(usuario, grupo, empresa)
    return auth_headers(usuario, empresa)


def test_crea_un_lider_con_email_sin_espacios_y_en_minusculas(client, cabeceras, db_session):
    respuesta = client.post(URL, headers=cabeceras, json={"nombre": "Ana Lider", "email": "  Ana.Lider@Dicsys.AI "})

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["nombre"] == "Ana Lider"
    assert cuerpo["email"] == "ana.lider@dicsys.ai"
    assert cuerpo["activo"] is True
    guardado = db_session.get(RecruitingLider, uuid.UUID(cuerpo["id"]))
    assert guardado.email == "ana.lider@dicsys.ai"


@pytest.mark.parametrize("email", [None, "", "   "])
def test_crea_un_lider_sin_email(client, cabeceras, email):
    datos = {"nombre": "Sin Mail"} if email is None else {"nombre": "Sin Mail", "email": email}

    respuesta = client.post(URL, headers=cabeceras, json=datos)

    assert respuesta.status_code == 201
    assert respuesta.json()["email"] is None


@pytest.mark.parametrize("email", ["sin-arroba", "a@", "@dicsys.ai", "dos@@dicsys.ai", "con espacio@dicsys.ai"])
def test_crear_con_email_invalido_da_error_y_no_guarda(client, cabeceras, db_session, email):
    respuesta = client.post(URL, headers=cabeceras, json={"nombre": "Mal Mail", "email": email})

    assert respuesta.status_code == 422
    assert db_session.query(RecruitingLider).filter(RecruitingLider.nombre == "Mal Mail").count() == 0


def test_edita_el_email_de_un_lider(client, cabeceras, db_session):
    creado = client.post(URL, headers=cabeceras, json={"nombre": "Pablo Lider"}).json()

    respuesta = client.put(f"{URL}/{creado['id']}", headers=cabeceras, json={"email": " PABLO@Dicsys.ai "})

    assert respuesta.status_code == 200
    assert respuesta.json()["email"] == "pablo@dicsys.ai"
    assert respuesta.json()["nombre"] == "Pablo Lider"
    db_session.expire_all()
    assert db_session.get(RecruitingLider, uuid.UUID(creado["id"])).email == "pablo@dicsys.ai"


def test_editar_sin_enviar_el_email_lo_conserva_y_enviarlo_vacio_lo_borra(client, cabeceras):
    creado = client.post(URL, headers=cabeceras, json={"nombre": "Zoe Lider", "email": "zoe@dicsys.ai"}).json()
    ruta = f"{URL}/{creado['id']}"

    desactivado = client.put(ruta, headers=cabeceras, json={"activo": False})
    assert desactivado.status_code == 200
    assert desactivado.json()["email"] == "zoe@dicsys.ai"
    assert desactivado.json()["activo"] is False

    borrado = client.put(ruta, headers=cabeceras, json={"email": ""})
    assert borrado.status_code == 200
    assert borrado.json()["email"] is None


def test_editar_con_email_invalido_da_error_y_conserva_el_anterior(client, cabeceras, db_session):
    creado = client.post(URL, headers=cabeceras, json={"nombre": "Lia Lider", "email": "lia@dicsys.ai"}).json()

    respuesta = client.put(f"{URL}/{creado['id']}", headers=cabeceras, json={"email": "no-es-un-mail"})

    assert respuesta.status_code == 422
    db_session.expire_all()
    assert db_session.get(RecruitingLider, uuid.UUID(creado["id"])).email == "lia@dicsys.ai"


def test_el_listado_incluye_el_email_y_los_lideres_existentes_sin_email(client, cabeceras, db_session):
    db_session.add(RecruitingLider(nombre="Vieja Lider", activo=True))
    db_session.commit()
    client.post(URL, headers=cabeceras, json={"nombre": "Nueva Lider", "email": "nueva@dicsys.ai"})

    filas = {f["nombre"]: f for f in client.get(URL, headers=cabeceras).json()}

    assert filas["Vieja Lider"]["email"] is None
    assert filas["Nueva Lider"]["email"] == "nueva@dicsys.ai"
    assert set(filas["Nueva Lider"]) == {"id", "nombre", "email", "activo"}


def test_otros_catalogos_no_aceptan_ni_devuelven_email(client, cabeceras):
    respuesta = client.post(
        "/api/v1/recruiting/parametros/reclutadores", headers=cabeceras, json={"nombre": "Rita", "email": "r@dicsys.ai"}
    )

    assert respuesta.status_code == 201
    assert "email" not in respuesta.json()
