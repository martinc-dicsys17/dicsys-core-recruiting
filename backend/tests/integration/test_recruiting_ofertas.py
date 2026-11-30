"""Ofertas laborales de Recruiting: registro (POST), respuesta (PUT), historial y listado por búsqueda.

Reglas: una oferta pertenece a una postulación vigente (búsqueda + candidato de la empresa activa); nace Pendiente y
solo se responde una vez (Aceptada o Rechazada, con una fecha no anterior al envío); a lo sumo una Pendiente por
postulación, las anteriores quedan como historial; el grupo EXTERNOS y quien no tiene el ítem Pipeline no operan."""

import uuid
from datetime import date, datetime

import pytest

from backend.modules.recruiting import ofertas_services
from backend.modules.recruiting.models import Candidato, GestionBusqueda, Oferta, Solicitud
from backend.tests.helpers.auth import auth_headers

pytestmark = pytest.mark.integration

PERMISOS = ["recruiting", "recruiting.gestion_busquedas"]
HOY = date(2026, 12, 15)
POSTULADA = datetime(2026, 11, 5, 12, 0, 0)


@pytest.fixture(autouse=True)
def _hoy(monkeypatch):
    monkeypatch.setattr(ofertas_services, "fecha_hoy", lambda: HOY)


@pytest.fixture
def empresa(data_factory):
    return data_factory.empresa()


@pytest.fixture
def usuario_con_grupo(data_factory, empresa):
    def crear(nombre_grupo="Recruiting", permisos=PERMISOS, empresa_del_usuario=None):
        destino = empresa_del_usuario or empresa
        usuario = data_factory.usuario()
        grupo = data_factory.grupo(
            nombre=nombre_grupo if nombre_grupo == "EXTERNOS" else f"{nombre_grupo} {uuid.uuid4().hex[:6]}"
        )
        data_factory.asignar_empresa(usuario, destino)
        data_factory.asignar_grupo(usuario, grupo, destino)
        data_factory.permisos(grupo, permisos)
        return usuario

    return crear


@pytest.fixture
def reclutador(usuario_con_grupo):
    return usuario_con_grupo("Recruiting")


@pytest.fixture
def postulacion(db_session):
    """Una postulación vigente (búsqueda + candidato + gestión) de la empresa dada."""

    def crear(empresa, *, etapa="Oferta", estado="En proceso", busqueda_estado="Abierta", blacklist=False, externo=None):
        busqueda = Solicitud(
            empresa_id=empresa.id,
            cliente="ACME",
            titulo="Dev",
            estado=busqueda_estado,
            fecha_creacion=date(2026, 11, 1),
            externo_id=externo.id if externo else None,
        )
        candidato = Candidato(
            empresa_id=empresa.id,
            nombre="Ana",
            apellido="Perez",
            email=f"{uuid.uuid4().hex}@example.com",
            is_blacklist=blacklist,
        )
        db_session.add_all([busqueda, candidato])
        db_session.flush()
        gestion = GestionBusqueda(
            empresa_id=empresa.id,
            oportunidad_id=busqueda.id,
            candidato_id=candidato.id,
            etapa_actual=etapa,
            estado=estado,
            created_at=POSTULADA,
        )
        db_session.add(gestion)
        db_session.commit()
        return gestion

    return crear


def url_postulacion(g) -> str:
    return f"/api/v1/recruiting/oportunidades/{g.oportunidad_id}/candidatos/{g.candidato_id}/ofertas"


def url_respuesta(oferta_id) -> str:
    return f"/api/v1/recruiting/ofertas/{oferta_id}/respuesta"


def registrar(client, g, usuario, empresa, envio="2026-12-01"):
    return client.post(url_postulacion(g), json={"fecha_envio": envio}, headers=auth_headers(usuario, empresa))


def responder(client, oferta_id, usuario, empresa, estado="Aceptada", fecha="2026-12-05"):
    return client.put(
        url_respuesta(oferta_id), json={"estado": estado, "fecha_respuesta": fecha}, headers=auth_headers(usuario, empresa)
    )


# --- Registro y respuesta ---------------------------------------------------------------------------------------------


def test_registrar_crea_una_oferta_pendiente_con_quien_la_registro(client, db_session, empresa, reclutador, postulacion):
    g = postulacion(empresa)

    respuesta = registrar(client, g, reclutador, empresa)

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert (cuerpo["estado"], cuerpo["fecha_envio"], cuerpo["fecha_respuesta"]) == ("Pendiente", "2026-12-01", None)
    assert cuerpo["registrado_por"] == reclutador.email
    guardada = db_session.get(Oferta, uuid.UUID(cuerpo["id"]))
    assert guardada.empresa_id == empresa.id and guardada.candidato_id == g.candidato_id


def test_aceptar_una_oferta(client, db_session, empresa, reclutador, postulacion):
    g = postulacion(empresa)
    oferta_id = registrar(client, g, reclutador, empresa).json()["id"]

    respuesta = responder(client, oferta_id, reclutador, empresa, "Aceptada", "2026-12-05")

    assert respuesta.status_code == 200
    assert (respuesta.json()["estado"], respuesta.json()["fecha_respuesta"]) == ("Aceptada", "2026-12-05")
    assert respuesta.json()["updated_by"] == reclutador.email


def test_rechazar_una_oferta(client, empresa, reclutador, postulacion):
    g = postulacion(empresa)
    oferta_id = registrar(client, g, reclutador, empresa).json()["id"]

    respuesta = responder(client, oferta_id, reclutador, empresa, "Rechazada", "2026-12-01")  # el mismo día vale

    assert respuesta.status_code == 200 and respuesta.json()["estado"] == "Rechazada"


def test_una_oferta_respondida_no_se_modifica(client, empresa, reclutador, postulacion):
    g = postulacion(empresa)
    oferta_id = registrar(client, g, reclutador, empresa).json()["id"]
    responder(client, oferta_id, reclutador, empresa, "Rechazada")

    respuesta = responder(client, oferta_id, reclutador, empresa, "Aceptada")

    assert respuesta.status_code == 409


def test_historial_conserva_las_ofertas_anteriores(client, empresa, reclutador, postulacion):
    g = postulacion(empresa)
    primera = registrar(client, g, reclutador, empresa, "2026-12-01").json()["id"]
    responder(client, primera, reclutador, empresa, "Rechazada", "2026-12-03")
    segunda = registrar(client, g, reclutador, empresa, "2026-12-10").json()["id"]

    historial = client.get(url_postulacion(g), headers=auth_headers(reclutador, empresa))

    assert historial.status_code == 200
    # la más reciente primero; la rechazada sigue como estaba
    assert [(o["id"], o["estado"]) for o in historial.json()] == [(segunda, "Pendiente"), (primera, "Rechazada")]


def test_listado_de_la_busqueda_trae_las_ofertas_de_todos_sus_candidatos(client, empresa, reclutador, postulacion):
    g = postulacion(empresa)
    registrar(client, g, reclutador, empresa)

    respuesta = client.get(
        f"/api/v1/recruiting/oportunidades/{g.oportunidad_id}/ofertas", headers=auth_headers(reclutador, empresa)
    )

    assert respuesta.status_code == 200
    assert [o["candidato_id"] for o in respuesta.json()] == [str(g.candidato_id)]


# --- Duplicados y validaciones ------------------------------------------------------------------------------------------


def test_no_se_registra_una_segunda_oferta_pendiente(client, db_session, empresa, reclutador, postulacion):
    g = postulacion(empresa)
    registrar(client, g, reclutador, empresa)

    respuesta = registrar(client, g, reclutador, empresa, "2026-12-02")

    assert respuesta.status_code == 409
    assert db_session.query(Oferta).filter(Oferta.oportunidad_id == g.oportunidad_id).count() == 1


def test_candidato_sin_postulacion_en_la_busqueda_es_404(client, db_session, empresa, reclutador, postulacion):
    g = postulacion(empresa)
    otro = postulacion(empresa)  # otro candidato en otra búsqueda
    sin_postulacion = f"/api/v1/recruiting/oportunidades/{g.oportunidad_id}/candidatos/{otro.candidato_id}/ofertas"

    respuesta = client.post(sin_postulacion, json={"fecha_envio": "2026-12-01"}, headers=auth_headers(reclutador, empresa))

    assert respuesta.status_code == 404
    assert db_session.query(Oferta).count() == 0


def test_candidato_inexistente_es_404(client, empresa, reclutador, postulacion):
    g = postulacion(empresa)
    inexistente = f"/api/v1/recruiting/oportunidades/{g.oportunidad_id}/candidatos/{uuid.uuid4()}/ofertas"

    respuesta = client.post(inexistente, json={"fecha_envio": "2026-12-01"}, headers=auth_headers(reclutador, empresa))

    assert respuesta.status_code == 404


def test_la_postulacion_dada_de_baja_no_admite_ofertas(client, db_session, empresa, reclutador, postulacion):
    g = postulacion(empresa)
    g.deleted_at, g.activo = datetime(2026, 12, 1), False
    db_session.commit()

    assert registrar(client, g, reclutador, empresa).status_code == 404


@pytest.mark.parametrize(
    "envio, detalle",
    [("2026-12-16", "futura"), ("2026-11-04", "anterior a la postulación")],
)
def test_fecha_de_envio_invalida(client, empresa, reclutador, postulacion, envio, detalle):
    g = postulacion(empresa)

    respuesta = registrar(client, g, reclutador, empresa, envio)

    assert respuesta.status_code == 400 and detalle in respuesta.json()["detail"]


@pytest.mark.parametrize("fecha, detalle", [("2026-11-30", "anterior al envío"), ("2026-12-16", "futura")])
def test_fecha_de_respuesta_invalida(client, empresa, reclutador, postulacion, fecha, detalle):
    g = postulacion(empresa)
    oferta_id = registrar(client, g, reclutador, empresa, "2026-12-01").json()["id"]

    respuesta = responder(client, oferta_id, reclutador, empresa, "Aceptada", fecha)

    assert respuesta.status_code == 400 and detalle in respuesta.json()["detail"]


def test_responder_una_oferta_que_no_existe_es_404(client, empresa, reclutador):
    assert responder(client, uuid.uuid4(), reclutador, empresa).status_code == 404


def test_el_estado_no_lo_manda_el_cliente_ni_admite_valores_raros(client, empresa, reclutador, postulacion):
    g = postulacion(empresa)
    cabeceras = auth_headers(reclutador, empresa)
    assert client.post(url_postulacion(g), json={"fecha_envio": "2026-12-01", "estado": "Aceptada"}, headers=cabeceras).status_code == 422
    oferta_id = registrar(client, g, reclutador, empresa).json()["id"]
    assert responder(client, oferta_id, reclutador, empresa, "Pendiente").status_code == 422
    assert responder(client, oferta_id, reclutador, empresa, "Quizas").status_code == 422


@pytest.mark.parametrize(
    "situacion",
    [
        {"estado": "Descartado", "etapa": "Descartados"},
        {"busqueda_estado": "Ganada"},
        {"blacklist": True},
    ],
)
def test_no_se_registran_ofertas_a_descartados_en_blacklist_ni_en_busquedas_ganadas(
    client, empresa, reclutador, postulacion, situacion
):
    g = postulacion(empresa, **situacion)

    assert registrar(client, g, reclutador, empresa).status_code == 409


# --- Empresa y permisos -----------------------------------------------------------------------------------------------------


def test_no_se_opera_sobre_postulaciones_de_otra_empresa(
    client, db_session, data_factory, empresa, reclutador, postulacion
):
    otra = data_factory.empresa()
    ajena = postulacion(otra)
    propia = postulacion(empresa)
    oferta_ajena = Oferta(
        empresa_id=otra.id, oportunidad_id=ajena.oportunidad_id, candidato_id=ajena.candidato_id, fecha_envio=date(2026, 12, 1)
    )
    cabeceras = auth_headers(reclutador, empresa)

    assert registrar(client, ajena, reclutador, empresa).status_code == 404
    assert client.get(url_postulacion(ajena), headers=cabeceras).status_code == 404
    assert client.get(f"/api/v1/recruiting/oportunidades/{ajena.oportunidad_id}/ofertas", headers=cabeceras).status_code == 404
    # y una oferta de la otra empresa no se puede responder con el token de ésta
    db_session.add(oferta_ajena)
    db_session.commit()
    oferta_id = oferta_ajena.id
    assert responder(client, oferta_id, reclutador, empresa).status_code == 404
    assert registrar(client, propia, reclutador, empresa).status_code == 201


def test_el_grupo_externos_no_registra_ni_consulta_ofertas(client, empresa, usuario_con_grupo, postulacion):
    externo = usuario_con_grupo("EXTERNOS")
    g = postulacion(empresa, externo=externo)
    cabeceras = auth_headers(externo, empresa)

    assert registrar(client, g, externo, empresa).status_code == 403
    assert client.get(url_postulacion(g), headers=cabeceras).status_code == 403
    assert client.get(f"/api/v1/recruiting/oportunidades/{g.oportunidad_id}/ofertas", headers=cabeceras).status_code == 403
    assert responder(client, uuid.uuid4(), externo, empresa).status_code in (403, 404)


def test_sin_el_item_pipeline_no_se_accede(client, empresa, usuario_con_grupo, postulacion):
    solo_dashboard = usuario_con_grupo("Gerencia", permisos=["recruiting", "recruiting.dashboard"])
    g = postulacion(empresa)

    assert registrar(client, g, solo_dashboard, empresa).status_code == 403
    assert client.get(url_postulacion(g), headers=auth_headers(solo_dashboard, empresa)).status_code == 403
    assert responder(client, uuid.uuid4(), solo_dashboard, empresa).status_code == 403


def test_sin_token_responde_401(client, postulacion, empresa):
    g = postulacion(empresa)
    assert client.post(url_postulacion(g), json={"fecha_envio": "2026-12-01"}).status_code == 401
