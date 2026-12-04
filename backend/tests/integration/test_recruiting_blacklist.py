"""Blacklist de candidatos: ingreso (POST /candidatos/{id}/blacklist), salida (DELETE), listado (GET /blacklist) y
exclusión de los bloqueados de la grilla general y de los candidatos compatibles con una búsqueda, y bloqueo de su
asignación a búsquedas y de sus movimientos en el pipeline.

Reglas: el motivo del catálogo es obligatorio y tiene que existir; el acceso es el de la ficha (empresa activa del JWT y
visibilidad por grupo); blacklist_date registra el último movimiento y al salir se conserva el último motivo."""

import uuid
from datetime import datetime

import pymupdf
import pytest

from backend.modules.recruiting.models import (
    Candidato,
    CandidatoDuplicado,
    GestionBusqueda,
    HistorialPipeline,
    Postulacion,
    RecruitingMotivoBlacklist,
    Solicitud,
)
from backend.tests.helpers.auth import auth_headers

pytestmark = pytest.mark.integration

URL_LISTADO = "/api/v1/recruiting/blacklist"
URL_MOTIVOS = "/api/v1/recruiting/blacklist/motivos"
PERMISOS = ["recruiting", "recruiting.candidatos", "recruiting.blacklist"]
MOTIVOS = ["Conducta inapropiada", "Datos falsos en el CV", "Abandono del proceso"]


def url(candidato_id) -> str:
    return f"/api/v1/recruiting/candidatos/{candidato_id}/blacklist"


@pytest.fixture
def empresa(data_factory):
    return data_factory.empresa()


@pytest.fixture
def motivos(db_session):
    """create_all no corre la 0007: se cargan algunos motivos con ids fijos."""
    db_session.add_all([RecruitingMotivoBlacklist(id=n, motivo=m) for n, m in enumerate(MOTIVOS, start=1)])
    db_session.commit()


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
def candidato(db_session):
    def crear(empresa, *, nombre="Ana", apellido="Lopez", creador=None, borrado=False, **extra):
        guardado = Candidato(
            empresa_id=empresa.id,
            nombre=nombre,
            apellido=apellido,
            email=f"{uuid.uuid4().hex}@example.com",
            estado="Activo",
            creador_id=creador.id if creador else None,
            activo=not borrado,
            deleted_at=datetime(2026, 1, 1) if borrado else None,
            **extra,
        )
        db_session.add(guardado)
        db_session.commit()
        return guardado

    return crear


def _recargar(db_session, candidato) -> Candidato:
    db_session.expire_all()
    return db_session.get(Candidato, candidato.id)


# --- Ingreso ---------------------------------------------------------------------------------------------------------


def test_ingreso_exitoso_guarda_estado_motivo_y_fecha(client, db_session, empresa, reclutador, candidato, motivos):
    c = candidato(empresa)
    antes = datetime.utcnow().replace(microsecond=0)

    respuesta = client.post(url(c.id), json={"motivo_blacklist_id": 2}, headers=auth_headers(reclutador, empresa))

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["is_blacklist"] is True
    assert cuerpo["motivo_blacklist_id"] == 2
    assert cuerpo["motivo_blacklist"] == "Datos falsos en el CV"
    assert cuerpo["blacklist_date"] is not None
    guardado = _recargar(db_session, c)
    assert guardado.is_blacklist is True
    assert guardado.motivo_blacklist_id == 2
    assert guardado.blacklist_date >= antes
    assert guardado.updated_by == reclutador.email


def test_la_ficha_devuelve_el_estado_de_blacklist(client, empresa, reclutador, candidato, motivos):
    c = candidato(empresa)
    headers = auth_headers(reclutador, empresa)
    ficha = client.get(f"/api/v1/recruiting/candidatos/{c.id}", headers=headers).json()
    assert (ficha["is_blacklist"], ficha["blacklist_date"], ficha["motivo_blacklist_id"], ficha["motivo_blacklist"]) == (
        False,
        None,
        None,
        None,
    )

    client.post(url(c.id), json={"motivo_blacklist_id": 1}, headers=headers)
    ficha = client.get(f"/api/v1/recruiting/candidatos/{c.id}", headers=headers).json()
    assert ficha["is_blacklist"] is True
    assert ficha["motivo_blacklist"] == "Conducta inapropiada"


def test_motivo_inexistente_responde_400_y_no_cambia_nada(client, db_session, empresa, reclutador, candidato, motivos):
    c = candidato(empresa)
    respuesta = client.post(url(c.id), json={"motivo_blacklist_id": 99}, headers=auth_headers(reclutador, empresa))

    assert respuesta.status_code == 400
    assert respuesta.json()["detail"] == "El motivo de Blacklist seleccionado no existe."
    guardado = _recargar(db_session, c)
    assert (guardado.is_blacklist, guardado.motivo_blacklist_id, guardado.blacklist_date) == (False, None, None)


@pytest.mark.parametrize("cuerpo", [{}, {"motivo_blacklist_id": None}, {"motivo_blacklist_id": 0}, {"motivo_blacklist_id": 1, "otro": 1}])
def test_motivo_ausente_o_invalido_responde_422(client, empresa, reclutador, candidato, motivos, cuerpo):
    c = candidato(empresa)
    assert client.post(url(c.id), json=cuerpo, headers=auth_headers(reclutador, empresa)).status_code == 422


def test_candidato_inexistente_responde_404(client, empresa, reclutador, motivos):
    headers = auth_headers(reclutador, empresa)
    assert client.post(url(uuid.uuid4()), json={"motivo_blacklist_id": 1}, headers=headers).status_code == 404
    assert client.delete(url(uuid.uuid4()), headers=headers).status_code == 404
    assert client.post(url("no-es-un-id"), json={"motivo_blacklist_id": 1}, headers=headers).status_code == 422


def test_candidato_dado_de_baja_responde_404(client, empresa, reclutador, candidato, motivos):
    c = candidato(empresa, borrado=True)
    assert client.post(url(c.id), json={"motivo_blacklist_id": 1}, headers=auth_headers(reclutador, empresa)).status_code == 404


def test_candidato_ya_bloqueado_responde_409_sin_pisar_motivo_ni_fecha(
    client, db_session, empresa, reclutador, candidato, motivos
):
    c = candidato(empresa)
    headers = auth_headers(reclutador, empresa)
    client.post(url(c.id), json={"motivo_blacklist_id": 1}, headers=headers)
    fecha = _recargar(db_session, c).blacklist_date

    respuesta = client.post(url(c.id), json={"motivo_blacklist_id": 3}, headers=headers)

    assert respuesta.status_code == 409
    assert respuesta.json()["detail"] == "El candidato ya está en la Blacklist."
    guardado = _recargar(db_session, c)
    assert (guardado.motivo_blacklist_id, guardado.blacklist_date) == (1, fecha)


# --- Salida (reactivación) -------------------------------------------------------------------------------------------


def test_reactivacion_quita_de_blacklist_actualiza_fecha_y_conserva_el_motivo(
    client, db_session, empresa, reclutador, candidato, motivos
):
    c = candidato(empresa)
    headers = auth_headers(reclutador, empresa)
    client.post(url(c.id), json={"motivo_blacklist_id": 3}, headers=headers)
    fecha_ingreso = _recargar(db_session, c).blacklist_date

    respuesta = client.delete(url(c.id), headers=headers)

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["is_blacklist"] is False
    assert cuerpo["motivo_blacklist_id"] == 3
    assert cuerpo["motivo_blacklist"] == "Abandono del proceso"
    guardado = _recargar(db_session, c)
    assert guardado.is_blacklist is False
    assert guardado.motivo_blacklist_id == 3
    assert guardado.blacklist_date >= fecha_ingreso


def test_reactivar_un_candidato_que_no_esta_bloqueado_responde_409(client, empresa, reclutador, candidato):
    c = candidato(empresa)
    respuesta = client.delete(url(c.id), headers=auth_headers(reclutador, empresa))
    assert respuesta.status_code == 409
    assert respuesta.json()["detail"] == "El candidato no está en la Blacklist."


def test_se_puede_volver_a_bloquear_con_otro_motivo(client, db_session, empresa, reclutador, candidato, motivos):
    c = candidato(empresa)
    headers = auth_headers(reclutador, empresa)
    client.post(url(c.id), json={"motivo_blacklist_id": 1}, headers=headers)
    client.delete(url(c.id), headers=headers)

    assert client.post(url(c.id), json={"motivo_blacklist_id": 2}, headers=headers).status_code == 200
    guardado = _recargar(db_session, c)
    assert (guardado.is_blacklist, guardado.motivo_blacklist_id) == (True, 2)


def test_un_motivo_en_uso_no_se_puede_borrar_del_catalogo(client, data_factory, empresa, reclutador, candidato, motivos):
    c = candidato(empresa)
    client.post(url(c.id), json={"motivo_blacklist_id": 1}, headers=auth_headers(reclutador, empresa))
    admin = data_factory.usuario(rol="admin")
    data_factory.asignar_empresa(admin, empresa)

    respuesta = client.delete("/api/v1/recruiting/parametros/motivos-blacklist/1", headers=auth_headers(admin, empresa))

    assert respuesta.status_code == 409


# --- Listado ---------------------------------------------------------------------------------------------------------


def _bloquear(client, headers, candidato, motivo_id):
    assert client.post(url(candidato.id), json={"motivo_blacklist_id": motivo_id}, headers=headers).status_code == 200


def test_listado_solo_trae_los_bloqueados_vigentes_con_motivo_y_fecha(client, empresa, reclutador, candidato, motivos):
    headers = auth_headers(reclutador, empresa)
    bloqueado = candidato(empresa, nombre="Bruno", apellido="Diaz", dni="30111222", telefono="+54 9 351 555-0101")
    reactivado = candidato(empresa, nombre="Carla", apellido="Gomez")
    candidato(empresa, nombre="Dario", apellido="Sin Bloqueo")
    _bloquear(client, headers, bloqueado, 2)
    _bloquear(client, headers, reactivado, 1)
    client.delete(url(reactivado.id), headers=headers)

    respuesta = client.get(URL_LISTADO, headers=headers)

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert (cuerpo["total"], cuerpo["pagina"], cuerpo["por_pagina"], cuerpo["total_paginas"]) == (1, 1, 20, 1)
    item = cuerpo["items"][0]
    assert item["id"] == str(bloqueado.id)
    assert (item["nombre"], item["apellido"], item["dni"], item["telefono"]) == ("Bruno", "Diaz", "30111222", "+54 9 351 555-0101")
    assert (item["motivo_blacklist_id"], item["motivo_blacklist"]) == (2, "Datos falsos en el CV")
    assert item["blacklist_date"] is not None


def test_listado_busca_sin_acentos_por_nombre_dni_y_telefono_y_filtra_por_motivo(
    client, empresa, reclutador, candidato, motivos
):
    headers = auth_headers(reclutador, empresa)
    jose = candidato(empresa, nombre="José", apellido="Pérez", dni="30111222", telefono="3515550101")
    ana = candidato(empresa, nombre="Ana", apellido="Lopez", dni="28999000")
    _bloquear(client, headers, jose, 1)
    _bloquear(client, headers, ana, 2)

    def ids(**parametros):
        return [i["id"] for i in client.get(URL_LISTADO, params=parametros, headers=headers).json()["items"]]

    assert ids(busqueda="jose perez") == [str(jose.id)]
    assert ids(busqueda="28999") == [str(ana.id)]
    assert ids(busqueda="5550101") == [str(jose.id)]
    assert ids(motivo_id=2) == [str(ana.id)]
    assert ids(motivo_id=2, busqueda="jose") == []
    assert set(ids()) == {str(jose.id), str(ana.id)}


def test_listado_pagina(client, empresa, reclutador, candidato, motivos):
    headers = auth_headers(reclutador, empresa)
    for n in range(3):
        _bloquear(client, headers, candidato(empresa, nombre=f"Persona{n}"), 1)

    cuerpo = client.get(URL_LISTADO, params={"pagina": 2, "por_pagina": 2}, headers=headers).json()

    assert (cuerpo["total"], cuerpo["pagina"], cuerpo["total_paginas"], len(cuerpo["items"])) == (3, 2, 2, 1)


def test_listado_excluye_los_dados_de_baja(client, db_session, empresa, reclutador, candidato, motivos):
    headers = auth_headers(reclutador, empresa)
    c = candidato(empresa)
    _bloquear(client, headers, c, 1)
    c.deleted_at = datetime(2026, 1, 1)
    db_session.commit()

    assert client.get(URL_LISTADO, headers=headers).json()["total"] == 0


# --- Permisos y aislamiento ------------------------------------------------------------------------------------------


def test_sin_token_responde_401(client):
    assert client.get(URL_LISTADO).status_code == 401
    assert client.delete(url(uuid.uuid4())).status_code == 401


def test_sin_el_item_candidatos_responde_403(client, empresa, usuario_con_grupo, candidato, motivos):
    usuario = usuario_con_grupo(permisos=["recruiting", "recruiting.gestion_busquedas"])
    headers = auth_headers(usuario, empresa)
    c = candidato(empresa)
    assert client.get(URL_LISTADO, headers=headers).status_code == 403
    assert client.post(url(c.id), json={"motivo_blacklist_id": 1}, headers=headers).status_code == 403
    assert client.delete(url(c.id), headers=headers).status_code == 403


def test_aislamiento_entre_empresas(client, data_factory, db_session, empresa, reclutador, usuario_con_grupo, candidato, motivos):
    otra = data_factory.empresa()
    de_otra = candidato(otra)
    reclutador_de_otra = usuario_con_grupo("Recruiting", empresa_del_usuario=otra)
    _bloquear(client, auth_headers(reclutador_de_otra, otra), de_otra, 1)
    headers = auth_headers(reclutador, empresa)

    assert client.post(url(de_otra.id), json={"motivo_blacklist_id": 2}, headers=headers).status_code == 404
    assert client.delete(url(de_otra.id), headers=headers).status_code == 404
    assert client.get(URL_LISTADO, headers=headers).json()["total"] == 0
    guardado = _recargar(db_session, de_otra)
    assert (guardado.is_blacklist, guardado.motivo_blacklist_id) == (True, 1)


def test_externos_solo_operan_y_ven_sus_propios_candidatos(client, empresa, reclutador, usuario_con_grupo, candidato, motivos):
    externo = usuario_con_grupo("EXTERNOS")
    propio = candidato(empresa, nombre="Propio", creador=externo)
    ajeno = candidato(empresa, nombre="Ajeno")
    _bloquear(client, auth_headers(reclutador, empresa), ajeno, 1)
    headers = auth_headers(externo, empresa)

    assert client.post(url(ajeno.id), json={"motivo_blacklist_id": 1}, headers=headers).status_code == 403
    assert client.delete(url(ajeno.id), headers=headers).status_code == 403
    _bloquear(client, headers, propio, 2)
    assert [i["id"] for i in client.get(URL_LISTADO, headers=headers).json()["items"]] == [str(propio.id)]


def test_los_motivos_se_leen_con_el_item_candidatos(client, empresa, reclutador, motivos):
    respuesta = client.get(URL_MOTIVOS, headers=auth_headers(reclutador, empresa))
    assert respuesta.status_code == 200
    assert [m["motivo"] for m in respuesta.json()] == MOTIVOS


# --- Ítem de menú y permiso propio «recruiting.blacklist» -----------------------------------------------------------


def test_el_listado_exige_el_item_blacklist(client, empresa, usuario_con_grupo, candidato, motivos):
    solo_candidatos = usuario_con_grupo(permisos=["recruiting", "recruiting.candidatos"])
    headers = auth_headers(solo_candidatos, empresa)
    c = candidato(empresa)

    assert client.get(URL_LISTADO, headers=headers).status_code == 403
    # La ficha de Candidatos sigue operando igual sin el ítem
    assert client.get(URL_MOTIVOS, headers=headers).status_code == 200
    _bloquear(client, headers, c, 1)
    assert client.delete(url(c.id), headers=headers).status_code == 200


def test_con_solo_el_item_blacklist_lista_filtra_y_reactiva(client, empresa, reclutador, usuario_con_grupo, candidato, motivos):
    solo_blacklist = usuario_con_grupo(permisos=["recruiting", "recruiting.blacklist"])
    headers = auth_headers(solo_blacklist, empresa)
    c = candidato(empresa)
    _bloquear(client, auth_headers(reclutador, empresa), c, 1)

    assert [i["id"] for i in client.get(URL_LISTADO, headers=headers).json()["items"]] == [str(c.id)]
    assert client.get(URL_MOTIVOS, headers=headers).status_code == 200
    assert client.delete(url(c.id), headers=headers).status_code == 200
    # Ingresar a la Blacklist sigue siendo de la ficha (ítem Candidatos)
    assert client.post(url(c.id), json={"motivo_blacklist_id": 1}, headers=headers).status_code == 403


def test_blacklist_aparece_en_permisos_y_se_guarda_por_grupo(client, data_factory, empresa):
    admin = data_factory.usuario(rol="admin")
    data_factory.asignar_empresa(admin, empresa)
    headers = auth_headers(admin, empresa)
    detalle = client.get("/api/v1/permisos/modulos/detalle", headers=headers).json()
    recruiting = next(m for m in detalle if m["codigo"] == "recruiting")
    assert {"codigo": "blacklist", "nombre": "Blacklist"}.items() <= next(
        i for i in recruiting["items"] if i["codigo"] == "blacklist"
    ).items()

    grupo = data_factory.grupo(nombre=f"Recruiting {uuid.uuid4().hex[:6]}")
    url_permisos = f"/api/v1/permisos/grupos/{grupo.id}/permisos"
    for habilitado in (True, False):
        cuerpo = {"permisos": [{"modulo": "recruiting", "tiene_acceso": True},
                               {"modulo": "recruiting.blacklist", "tiene_acceso": habilitado}]}
        assert client.put(url_permisos, json=cuerpo, headers=headers).status_code == 200
        guardados = {p["modulo"]: p["tiene_acceso"] for p in client.get(f"/api/v1/permisos/grupos/{grupo.id}", headers=headers).json()["permisos"]}
        assert guardados["recruiting.blacklist"] is habilitado


@pytest.mark.parametrize("permisos, visible", [
    (["recruiting", "recruiting.candidatos", "recruiting.blacklist"], True),
    (["recruiting", "recruiting.candidatos"], False),
])
def test_el_menu_muestra_blacklist_segun_el_grupo(client, empresa, usuario_con_grupo, permisos, visible):
    headers = auth_headers(usuario_con_grupo(permisos=permisos), empresa)
    menus = client.get("/api/v1/menus", headers=headers).json()["items"]
    items = {i["codigo"]: i for i in next(m for m in menus if m["codigo"] == "recruiting")["items"]}

    assert "candidatos" in items
    assert ("blacklist" in items) is visible
    if visible:
        assert items["blacklist"]["ruta"] == "recruiting.blacklist"


# --- Exclusión: grilla general y candidatos compatibles ---------------------------------------------------------------

URL_GRILLA = "/api/v1/recruiting/candidatos"
PERMISOS_CON_BUSQUEDAS = ["recruiting", "recruiting.candidatos", "recruiting.oportunidades"]


@pytest.fixture
def con_busquedas(usuario_con_grupo):
    return usuario_con_grupo("Recruiting", permisos=PERMISOS_CON_BUSQUEDAS)


@pytest.fixture
def busqueda(db_session):
    def crear(empresa, **extra):
        guardada = Solicitud(
            empresa_id=empresa.id,
            id_busqueda=f"OP-{uuid.uuid4().hex[:6].upper()}",
            cliente="Acme",
            titulo=f"Busqueda {uuid.uuid4().hex[:6]}",
            estado="Abierta",
            tipo="Efectiva",
            **extra,
        )
        db_session.add(guardada)
        db_session.commit()
        return guardada

    return crear


def _grilla(client, headers, **parametros):
    return client.get(URL_GRILLA, params=parametros, headers=headers).json()


def _compatibles(client, headers, busqueda_id, **parametros):
    respuesta = client.get(
        f"/api/v1/recruiting/oportunidades/{busqueda_id}/candidatos-compatibles", params=parametros, headers=headers
    )
    assert respuesta.status_code == 200
    return [i["id"] for i in respuesta.json()]


def test_la_grilla_muestra_al_normal_y_no_al_bloqueado(client, empresa, reclutador, candidato, motivos):
    headers = auth_headers(reclutador, empresa)
    normal = candidato(empresa, nombre="Normal")
    bloqueado = candidato(empresa, nombre="Bloqueado")
    _bloquear(client, headers, bloqueado, 1)

    cuerpo = _grilla(client, headers)

    assert [i["id"] for i in cuerpo["items"]] == [str(normal.id)]
    assert cuerpo["total"] == 1


def test_la_grilla_conserva_filtros_y_paginacion_sin_los_bloqueados(client, empresa, reclutador, candidato, motivos):
    headers = auth_headers(reclutador, empresa)
    seniors = [candidato(empresa, nombre=f"Senior{n}", apellido="Garcia", seniority="Senior") for n in range(3)]
    candidato(empresa, nombre="Junior", apellido="Garcia", seniority="Junior")
    for n in range(2):
        _bloquear(client, headers, candidato(empresa, nombre=f"Vetado{n}", apellido="Garcia", seniority="Senior"), 1)

    # Filtros: búsqueda por texto y seniority, sin los bloqueados que también coinciden
    filtrada = _grilla(client, headers, busqueda="garcia", seniority="Senior")
    assert {i["id"] for i in filtrada["items"]} == {str(c.id) for c in seniors}
    assert all(not i["is_blacklist"] for i in filtrada["items"])

    # Paginación: el total y las páginas se cuentan sin los bloqueados (el filtro va antes de paginar)
    pagina_1 = _grilla(client, headers, busqueda="garcia", seniority="Senior", pagina=1, por_pagina=2)
    pagina_2 = _grilla(client, headers, busqueda="garcia", seniority="Senior", pagina=2, por_pagina=2)
    assert (pagina_1["total"], pagina_1["total_paginas"], len(pagina_1["items"])) == (3, 2, 2)
    assert (pagina_2["total"], pagina_2["pagina"], len(pagina_2["items"])) == (3, 2, 1)
    vistos = {i["id"] for i in pagina_1["items"] + pagina_2["items"]}
    assert vistos == {str(c.id) for c in seniors}


def test_compatibles_muestra_al_normal_y_nunca_al_bloqueado(client, empresa, con_busquedas, busqueda, candidato, motivos):
    headers = auth_headers(con_busquedas, empresa)
    guardada = busqueda(empresa, skills=["Python", "SQL"])
    normal = candidato(empresa, nombre="Normal", skills=["python"])
    bloqueado = candidato(empresa, nombre="Bloqueado", skills=["python", "sql"])  # coincidencia total
    candidato(empresa, nombre="Sin coincidencia", skills=["Cobol"])
    _bloquear(client, headers, bloqueado, 1)

    assert _compatibles(client, headers, guardada.id) == [str(normal.id)]
    assert _compatibles(client, headers, guardada.id, q="Bloqueado") == []


def test_los_bloqueados_no_ocupan_el_tope_de_compatibles(
    client, db_session, empresa, con_busquedas, busqueda, candidato, motivos
):
    """El tope de 100 candidatos se aplica después de excluir la Blacklist: 100 bloqueados más recientes no tapan al
    normal más antiguo."""
    headers = auth_headers(con_busquedas, empresa)
    guardada = busqueda(empresa, skills=["Python"])
    normal = candidato(empresa, nombre="Antiguo", created_at=datetime(2025, 1, 1), skills=["Python"])
    db_session.add_all(
        [
            Candidato(
                empresa_id=empresa.id,
                nombre=f"Vetado{n}",
                apellido="X",
                email=f"{uuid.uuid4().hex}@example.com",
                estado="Activo",
                is_blacklist=True,
                motivo_blacklist_id=1,
                skills=["Python"],
                created_at=datetime(2026, 1, 1),
            )
            for n in range(100)
        ]
    )
    db_session.commit()

    assert _compatibles(client, headers, guardada.id) == [str(normal.id)]


def test_la_exclusion_respeta_el_aislamiento_entre_empresas(
    client, data_factory, empresa, con_busquedas, usuario_con_grupo, busqueda, candidato, motivos
):
    otra = data_factory.empresa()
    de_otra = usuario_con_grupo("Recruiting", permisos=PERMISOS_CON_BUSQUEDAS, empresa_del_usuario=otra)
    propio = candidato(empresa, nombre="Propio", skills=["Python"])
    normal_otra = candidato(otra, nombre="NormalOtra", skills=["Python"])
    _bloquear(client, auth_headers(de_otra, otra), candidato(otra, nombre="VetadoOtra", skills=["Python"]), 1)

    headers = auth_headers(con_busquedas, empresa)
    assert [i["id"] for i in _grilla(client, headers)["items"]] == [str(propio.id)]
    assert _compatibles(client, headers, busqueda(empresa, skills=["Python"]).id) == [str(propio.id)]
    headers_otra = auth_headers(de_otra, otra)
    assert [i["id"] for i in _grilla(client, headers_otra)["items"]] == [str(normal_otra.id)]
    assert _compatibles(client, headers_otra, busqueda(otra, skills=["Python"]).id) == [str(normal_otra.id)]


def test_al_reactivarlo_vuelve_a_la_grilla_y_a_compatibles(client, empresa, con_busquedas, busqueda, candidato, motivos):
    headers = auth_headers(con_busquedas, empresa)
    guardada = busqueda(empresa, skills=["Python"])
    c = candidato(empresa, nombre="Reactivado", seniority="Senior", skills=["python"])
    _bloquear(client, headers, c, 2)
    assert _grilla(client, headers, seniority="Senior")["total"] == 0
    assert _compatibles(client, headers, guardada.id) == []

    assert client.delete(url(c.id), headers=headers).status_code == 200

    assert [i["id"] for i in _grilla(client, headers, seniority="Senior")["items"]] == [str(c.id)]
    assert _compatibles(client, headers, guardada.id) == [str(c.id)]
    # Si no cumple los demás filtros, sigue sin aparecer
    assert _grilla(client, headers, seniority="Junior")["total"] == 0


# --- Bloqueo de asignaciones y movimientos en el pipeline ------------------------------------------------------------

PERMISOS_PIPELINE = ["recruiting", "recruiting.candidatos", "recruiting.oportunidades", "recruiting.gestion_busquedas"]
MENSAJE_ASIGNAR = "No se puede asignar este candidato porque está en Blacklist"
MENSAJE_MOVER = "No se puede mover este candidato en el pipeline porque está en Blacklist"


@pytest.fixture
def operador(usuario_con_grupo):
    return usuario_con_grupo("Recruiting", permisos=PERMISOS_PIPELINE)


def _asignar(client, headers, busqueda_id, candidato_id):
    return client.post(
        f"/api/v1/recruiting/oportunidades/{busqueda_id}/candidatos", json={"candidato_id": str(candidato_id)}, headers=headers
    )


def _mover(client, headers, busqueda_id, candidato_id, **datos):
    return client.put(
        f"/api/v1/recruiting/oportunidades/{busqueda_id}/candidatos/{candidato_id}/etapa", json=datos, headers=headers
    )


def _filas(db_session, modelo, busqueda_id, candidato_id):
    db_session.expire_all()
    columna = modelo.solicitud_id if modelo is Postulacion else modelo.oportunidad_id
    return db_session.query(modelo).filter(columna == busqueda_id, modelo.candidato_id == candidato_id).all()


def test_no_se_asigna_un_bloqueado_y_no_se_crea_postulacion_ni_gestion(
    client, db_session, empresa, operador, busqueda, candidato, motivos
):
    headers = auth_headers(operador, empresa)
    guardada = busqueda(empresa)
    c = candidato(empresa)
    _bloquear(client, headers, c, 1)

    respuesta = _asignar(client, headers, guardada.id, c.id)

    assert respuesta.status_code == 409
    assert respuesta.json()["detail"] == MENSAJE_ASIGNAR
    assert _filas(db_session, Postulacion, guardada.id, c.id) == []
    assert _filas(db_session, GestionBusqueda, guardada.id, c.id) == []
    assert _filas(db_session, HistorialPipeline, guardada.id, c.id) == []


def test_un_candidato_normal_se_asigna_y_se_mueve(client, empresa, operador, busqueda, candidato):
    headers = auth_headers(operador, empresa)
    guardada = busqueda(empresa)
    c = candidato(empresa)

    assert _asignar(client, headers, guardada.id, c.id).status_code == 201
    respuesta = _mover(client, headers, guardada.id, c.id, etapa_actual="Screening")
    assert respuesta.status_code == 200
    assert respuesta.json()["etapa_actual"] == "Screening"


def test_no_se_mueve_ni_descarta_un_bloqueado_y_su_gestion_queda_intacta(
    client, db_session, empresa, operador, busqueda, candidato, motivos
):
    headers = auth_headers(operador, empresa)
    guardada = busqueda(empresa)
    c = candidato(empresa)
    assert _asignar(client, headers, guardada.id, c.id).status_code == 201
    assert _mover(client, headers, guardada.id, c.id, etapa_actual="Screening").status_code == 200
    _bloquear(client, headers, c, 1)
    historial_previo = len(_filas(db_session, HistorialPipeline, guardada.id, c.id))

    # Al bloquearlo, la postulación y la gestión que ya tenía siguen como estaban
    gestion = _filas(db_session, GestionBusqueda, guardada.id, c.id)[0]
    postulacion = _filas(db_session, Postulacion, guardada.id, c.id)[0]
    assert (gestion.etapa_actual, gestion.estado, gestion.activo, gestion.deleted_at) == ("Screening", "En proceso", True, None)
    assert postulacion.deleted_at is None

    intentos = [
        {"etapa_actual": "Entrevista RRHH"},
        {"etapa_actual": "Descartados", "estado": "Descartado", "motivo_descarte": "Cualquiera"},
        {"etapa_actual": "Entrevista RRHH", "feedback_etapa": "Reingreso"},
    ]
    for datos in intentos:
        respuesta = _mover(client, headers, guardada.id, c.id, **datos)
        assert respuesta.status_code == 409, datos
        assert respuesta.json()["detail"] == MENSAJE_MOVER

    gestion = _filas(db_session, GestionBusqueda, guardada.id, c.id)[0]
    assert (gestion.etapa_actual, gestion.estado, gestion.activo, gestion.motivo_descarte) == (
        "Screening",
        "En proceso",
        True,
        None,
    )
    assert len(_filas(db_session, HistorialPipeline, guardada.id, c.id)) == historial_previo
    assert _filas(db_session, Postulacion, guardada.id, c.id)[0].deleted_at is None


def test_mover_un_bloqueado_sin_gestion_no_la_crea(client, db_session, empresa, operador, busqueda, candidato, motivos):
    """El pipeline crea la gestión si el candidato todavía no estaba en la búsqueda: para un bloqueado no lo hace."""
    headers = auth_headers(operador, empresa)
    guardada = busqueda(empresa)
    c = candidato(empresa)
    _bloquear(client, headers, c, 1)

    respuesta = _mover(client, headers, guardada.id, c.id, etapa_actual="Candidato")

    assert respuesta.status_code == 409
    assert _filas(db_session, GestionBusqueda, guardada.id, c.id) == []


def test_reactivado_se_vuelve_a_asignar_y_a_mover(client, empresa, operador, busqueda, candidato, motivos):
    headers = auth_headers(operador, empresa)
    guardada = busqueda(empresa)
    c = candidato(empresa)
    _bloquear(client, headers, c, 1)
    assert _asignar(client, headers, guardada.id, c.id).status_code == 409

    assert client.delete(url(c.id), headers=headers).status_code == 200

    assert _asignar(client, headers, guardada.id, c.id).status_code == 201
    assert _mover(client, headers, guardada.id, c.id, etapa_actual="Screening").status_code == 200


def test_bloqueo_de_operaciones_respeta_el_aislamiento_entre_empresas(
    client, db_session, data_factory, empresa, operador, usuario_con_grupo, busqueda, candidato, motivos
):
    """Un bloqueado de otra empresa no existe para la empresa activa (404, sin revelar que está en Blacklist), y el
    bloqueo de otra empresa no afecta a los candidatos propios."""
    otra = data_factory.empresa()
    de_otra = usuario_con_grupo("Recruiting", permisos=PERMISOS_PIPELINE, empresa_del_usuario=otra)
    vetado_otra = candidato(otra)
    _bloquear(client, auth_headers(de_otra, otra), vetado_otra, 1)
    headers = auth_headers(operador, empresa)
    guardada = busqueda(empresa)

    assert _asignar(client, headers, guardada.id, vetado_otra.id).status_code == 404
    assert _mover(client, headers, guardada.id, vetado_otra.id, etapa_actual="Candidato").status_code == 404
    assert _filas(db_session, GestionBusqueda, guardada.id, vetado_otra.id) == []
    assert _asignar(client, headers, guardada.id, candidato(empresa).id).status_code == 201


# --- Búsquedas elegibles ---------------------------------------------------------------------------------------------


def test_un_bloqueado_no_recibe_busquedas_elegibles_y_al_reactivarlo_vuelven(
    client, empresa, operador, busqueda, candidato, motivos
):
    headers = auth_headers(operador, empresa)
    guardada = busqueda(empresa, skills=["Python"], seniority="Senior")
    c = candidato(empresa, seniority="Senior", skills=["python"])

    def elegibles():
        respuesta = client.get(f"/api/v1/recruiting/candidatos/{c.id}/busquedas-elegibles", headers=headers)
        assert respuesta.status_code == 200
        return [b["id"] for b in respuesta.json()]

    assert elegibles() == [str(guardada.id)]
    _bloquear(client, headers, c, 1)
    assert elegibles() == []
    client.delete(url(c.id), headers=headers)
    assert elegibles() == [str(guardada.id)]


# --- Kanban, contadores y dashboards ---------------------------------------------------------------------------------


def test_kanban_y_contadores_excluyen_al_bloqueado_sin_tocar_su_gestion(
    client, db_session, empresa, operador, busqueda, candidato, motivos
):
    headers = auth_headers(operador, empresa)
    guardada = busqueda(empresa)
    normal, vetado = candidato(empresa, nombre="Normal"), candidato(empresa, nombre="Vetado")
    for c in (normal, vetado):
        assert _asignar(client, headers, guardada.id, c.id).status_code == 201
    assert _mover(client, headers, guardada.id, vetado.id, etapa_actual="Screening").status_code == 200
    base = f"/api/v1/recruiting/oportunidades/{guardada.id}"

    def vistas():
        tabla = client.get(f"{base}/pipeline-candidatos", headers=headers).json()
        columna = client.get(f"{base}/pipeline-columna/screening", headers=headers).json()
        resumen = client.get("/api/v1/recruiting/pipeline-resumen", headers=headers).json()
        fila = next(i for i in resumen["items"] if i["id"] == str(guardada.id))
        contadores = client.get(f"{base}/pipeline-contadores", headers=headers).json()
        ficha = client.get(base, headers=headers).json()
        asignados = client.get(f"{base}/candidatos", headers=headers).json()
        return {
            "tabla": sorted(f["candidato_id"] for f in tabla),
            "columna": sorted(f["candidato_id"] for f in columna),
            "resumen": (fila["columnas"]["screening"], fila["total"]),
            "contadores": contadores["total"],
            "embudo": (ficha["candidatos_pipeline"], ficha["q_activos"]),
            "asignados": sorted(f["candidato_id"] for f in asignados),
        }

    ambos = sorted([str(normal.id), str(vetado.id)])
    antes = vistas()
    assert antes == {
        "tabla": ambos, "columna": ambos, "resumen": (2, 2), "contadores": 2, "embudo": (2, 2), "asignados": ambos,
    }

    _bloquear(client, headers, vetado, 1)
    assert vistas() == {
        "tabla": [str(normal.id)],
        "columna": [str(normal.id)],
        "resumen": (1, 1),
        "contadores": 1,
        "embudo": (1, 1),
        # «Candidatos asignados» de la búsqueda: la gestión se conserva y se sigue viendo
        "asignados": ambos,
    }
    gestion = _filas(db_session, GestionBusqueda, guardada.id, vetado.id)[0]
    assert (gestion.etapa_actual, gestion.estado, gestion.activo, gestion.deleted_at) == ("Screening", "En proceso", True, None)

    client.delete(url(vetado.id), headers=headers)
    assert vistas() == antes


def test_dashboard_de_recruiting_no_cuenta_a_los_bloqueados(
    client, empresa, usuario_con_grupo, busqueda, candidato, motivos
):
    usuario = usuario_con_grupo("Recruiting", permisos=PERMISOS_PIPELINE + ["recruiting.dashboard"])
    headers = auth_headers(usuario, empresa)
    guardada = busqueda(empresa)
    normal, vetado = candidato(empresa, nombre="Normal"), candidato(empresa, nombre="Vetado")
    for c in (normal, vetado):
        assert _asignar(client, headers, guardada.id, c.id).status_code == 201

    def tablero():
        cuerpo = client.get("/api/v1/recruiting/dashboard", headers=headers).json()
        nuevos = {a["id"] for a in cuerpo["avisos"] if a["tipo"] == "candidato_nuevo"}
        return cuerpo["kpis"]["total_candidatos"], cuerpo["kpis"]["postulaciones_en_proceso"], nuevos

    assert tablero() == (2, 2, {str(normal.id), str(vetado.id)})
    _bloquear(client, headers, vetado, 1)
    assert tablero() == (1, 1, {str(normal.id)})
    client.delete(url(vetado.id), headers=headers)
    assert tablero() == (2, 2, {str(normal.id), str(vetado.id)})


# --- Carga de CV y altas con el email de un bloqueado ----------------------------------------------------------------

CV_ORIGINAL = "recruiting/cv/original.pdf"


def pdf_de_cv(email: str, nombre: str = "Juan Perez") -> bytes:
    documento = pymupdf.open()
    pagina = documento.new_page()
    texto = f"{nombre}\nBackend Developer\n{email}\n+54 351 1234567\nCordoba, Argentina\nExperiencia con Python y SQL"
    pagina.insert_text((72, 72), texto, fontsize=12)
    contenido = documento.tobytes()
    documento.close()
    return contenido


@pytest.fixture
def vetado(client, empresa, operador, candidato, motivos):
    """Candidato en Blacklist con CV y datos propios, para comprobar que ninguna carga los pisa."""
    c = candidato(empresa, nombre="Original", apellido="Vetado", cv_url=CV_ORIGINAL)
    _bloquear(client, auth_headers(operador, empresa), c, 1)
    return c


def _intacto(db_session, c, empresa) -> None:
    db_session.expire_all()
    mismos = db_session.query(Candidato).filter(Candidato.empresa_id == empresa.id, Candidato.email == c.email).all()
    assert [(x.id, x.nombre, x.cv_url, x.is_blacklist) for x in mismos] == [(c.id, "Original", CV_ORIGINAL, True)]
    assert db_session.query(GestionBusqueda).filter(GestionBusqueda.candidato_id == c.id).count() == 0


def _subir(client, ruta, contenido, headers, nombre="cv.pdf"):
    return client.post(f"/api/v1/recruiting/{ruta}", files={"archivo": (nombre, contenido, "application/pdf")}, headers=headers)


@pytest.mark.parametrize("ruta", ["candidatos/cargar-cv", "candidatos/actualizar-cv"])
def test_carga_individual_y_actualizacion_de_cv_de_un_bloqueado_se_rechazan(
    client, db_session, empresa, operador, vetado, ruta
):
    respuesta = _subir(client, ruta, pdf_de_cv(vetado.email, nombre="Nombre Nuevo"), auth_headers(operador, empresa))

    assert respuesta.status_code == 409
    assert "está en Blacklist" in respuesta.json()["detail"]
    _intacto(db_session, vetado, empresa)


def test_carga_masiva_rechaza_solo_el_cv_del_bloqueado_y_sigue_con_el_resto(
    client, db_session, empresa, operador, vetado
):
    nuevo = f"{uuid.uuid4().hex}@example.com"
    respuesta = client.post(
        "/api/v1/recruiting/candidatos/cargar-cv-masivo",
        files=[
            ("archivos", ("vetado.pdf", pdf_de_cv(vetado.email), "application/pdf")),
            ("archivos", ("nuevo.pdf", pdf_de_cv(nuevo, nombre="Ana Nueva"), "application/pdf")),
        ],
        headers=auth_headers(operador, empresa),
    )

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert (cuerpo["resumen"]["creados"], cuerpo["resumen"]["errores_validacion"]) == (1, 1)
    por_archivo = {r["archivo"]: r for r in cuerpo["resultados"]}
    assert por_archivo["nuevo.pdf"]["resultado"] == "creado"
    assert por_archivo["vetado.pdf"]["resultado"] == "error_validacion"
    assert "está en Blacklist" in por_archivo["vetado.pdf"]["mensaje"]
    _intacto(db_session, vetado, empresa)


def test_alta_manual_con_el_email_de_un_bloqueado_no_actualiza_su_ficha(
    client, db_session, empresa, operador, vetado
):
    respuesta = client.post(
        "/api/v1/recruiting/candidatos",
        json={"nombre": "Pisado", "apellido": "X", "email": vetado.email.upper()},
        headers=auth_headers(operador, empresa),
    )

    assert respuesta.status_code == 409
    assert "está en Blacklist" in respuesta.json()["detail"]
    _intacto(db_session, vetado, empresa)


def test_subir_cv_a_la_ficha_de_un_bloqueado_se_rechaza(client, db_session, empresa, operador, vetado):
    respuesta = _subir(client, f"candidatos/{vetado.id}/cv", pdf_de_cv(vetado.email), auth_headers(operador, empresa))

    assert respuesta.status_code == 409
    assert respuesta.json()["detail"] == "El candidato está en Blacklist: no se puede reemplazar su CV."
    _intacto(db_session, vetado, empresa)


@pytest.fixture
def externo_con_busqueda(usuario_con_grupo, busqueda, empresa):
    """Usuario EXTERNOS con una búsqueda asignada (la única desde la que puede cargar CV o dar altas)."""
    externo = usuario_con_grupo("EXTERNOS", permisos=["recruiting", "recruiting.candidatos", "recruiting.oportunidades"])
    return externo, busqueda(empresa, externo_id=externo.id)


def test_carga_de_cv_y_alta_desde_una_busqueda_asignada_no_asocian_al_bloqueado(
    client, db_session, empresa, vetado, externo_con_busqueda
):
    externo, asignada = externo_con_busqueda
    headers = auth_headers(externo, empresa)

    carga = _subir(client, f"oportunidades/{asignada.id}/candidatos/cargar-cv", pdf_de_cv(vetado.email), headers)
    alta = client.post(
        f"/api/v1/recruiting/oportunidades/{asignada.id}/candidatos/nuevo",
        json={"nombre": "Pisado", "apellido": "X", "email": vetado.email},
        headers=headers,
    )

    for respuesta in (carga, alta):
        assert respuesta.status_code == 409, respuesta.text
        assert "está en Blacklist" in respuesta.json()["detail"]
    _intacto(db_session, vetado, empresa)


def test_resolver_un_caso_duplicado_de_un_bloqueado_no_reemplaza_su_cv(
    client, db_session, empresa, usuario_con_grupo, busqueda, vetado
):
    interno = usuario_con_grupo("Recruiting", permisos=PERMISOS_PIPELINE + ["recruiting.dashboard"])
    caso = CandidatoDuplicado(
        empresa_id=empresa.id,
        candidato_id=vetado.id,
        oportunidad_id=busqueda(empresa).id,
        archivo_temp_key="recruiting/cv_duplicados/nuevo.pdf",
        nombre_archivo="nuevo.pdf",
        datos_nuevo={"nombre": "Pisado"},
        estado="pendiente",
    )
    db_session.add(caso)
    db_session.commit()
    headers = auth_headers(interno, empresa)
    ruta = f"/api/v1/recruiting/candidatos-duplicados/{caso.id}/resolver"

    actualizar = client.post(ruta, json={"accion": "actualizar"}, headers=headers)
    assert actualizar.status_code == 409
    assert "está en Blacklist" in actualizar.json()["detail"]
    db_session.expire_all()
    assert db_session.get(CandidatoDuplicado, caso.id).estado == "pendiente"
    _intacto(db_session, vetado, empresa)

    # «Conservar» resuelve el caso sin tocar la ficha (y sin asociarlo: la asignación se rechaza)
    assert client.post(ruta, json={"accion": "conservar"}, headers=headers).status_code == 200
    _intacto(db_session, vetado, empresa)


def test_el_bloqueo_de_otra_empresa_no_frena_la_carga_en_la_propia(
    client, db_session, data_factory, empresa, operador, usuario_con_grupo, candidato, motivos
):
    otra = data_factory.empresa()
    email = f"{uuid.uuid4().hex}@example.com"
    vetado_otra = Candidato(empresa_id=otra.id, nombre="Otra", apellido="Empresa", email=email, estado="Activo")
    db_session.add(vetado_otra)
    db_session.commit()
    _bloquear(client, auth_headers(usuario_con_grupo("Recruiting", empresa_del_usuario=otra), otra), vetado_otra, 1)

    respuesta = _subir(client, "candidatos/cargar-cv", pdf_de_cv(email), auth_headers(operador, empresa))

    assert respuesta.status_code == 201, respuesta.text
    db_session.expire_all()
    assert db_session.get(Candidato, vetado_otra.id).is_blacklist is True


def test_al_reactivarlo_la_carga_vuelve_a_tratarlo_como_un_candidato_existente(
    client, empresa, operador, vetado
):
    headers = auth_headers(operador, empresa)
    assert client.delete(url(vetado.id), headers=headers).status_code == 200

    respuesta = _subir(client, "candidatos/cargar-cv", pdf_de_cv(vetado.email), headers)

    # Ya no es Blacklist: es el duplicado de siempre (el CV distinto se ofrece para comparar)
    assert respuesta.status_code == 409
    assert "Blacklist" not in str(respuesta.json())
