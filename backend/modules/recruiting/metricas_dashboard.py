"""Métricas del Dashboard de Recruiting: tiempo de cierre, embudo de conversión, aceptación de ofertas y cancelación de
búsquedas, por período (mes, trimestre o todos los meses, de un año o de todos), área (departamentos de Nómina) y
seniority (catálogo de niveles). Una sola respuesta alimenta toda la pantalla.

Fuentes (sin cambios de esquema):
- Búsquedas: recruiting_oportunidades (fecha_creacion = apertura, estado, area, seniority).
- Postulaciones: recruiting_gestionBusqueda, una fila por candidato y búsqueda (restricción única), así que contar filas
  es contar postulaciones únicas.
- Movimientos: recruiting_historial_pipeline. Cada cambio de etapa deja su fila y el pase a Ingreso cierra la búsqueda
  como Ganada en la misma transacción.

Todo se agrega en la base con un número fijo de consultas (sin N+1). Las fechas son UTC, como fecha_creacion y los
filtros de fecha del Manager Dashboard.

Acceso: el ítem recruiting.dashboard (lo exige el router) y el alcance de siempre (AlcanceRecruiting: EXTERNOS solo
ve sus búsquedas asignadas). Qué dashboard ve cada uno lo decide solo el rol de Dicsys Core (Usuario.rol, el campo
«Rol» de la edición de usuarios, el mismo que exige require_admin): rol Administrador → Manager Dashboard (recibe además
la sección `gerencial`: volumen de búsquedas e ingresos por mes); rol Usuario → Dashboard normal (`gerencial` en None).
Los grupos de permisos siguen controlando el acceso funcional (el ítem).
"""

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import Date, and_, case, cast, exists, func, literal, or_, select, union
from sqlalchemy.orm import Session

from backend.modules.nomina.models import Departamento
from backend.modules.recruiting.filtros_dashboard import (
    Periodo,
    agrupar_meses,
    clave_agrupada,
    clave_area_texto,
    condiciones_busqueda,
    texto_area,
)
from backend.modules.recruiting.manager_dashboard import ETAPA_DESCARTE, ETAPAS_PIPELINE, normalizar_etapa
from backend.modules.recruiting.models import (
    Candidato,
    GestionBusqueda,
    HistorialPipeline,
    Oferta,
    RecruitingNivelSeniority,
    Solicitud,
    fecha_hoy,
)
from backend.modules.recruiting.schemas import (
    ANIO_MINIMO_PERIODO,
    RecruitingMetricas,
    RecruitingMetricasFiltros,
    RMAceptacionOfertas,
    RMCancelacion,
    RMCierreMes,
    RMDistribucionEtapa,
    RMEmbudo,
    RMEmbudoMes,
    RMEtapaEmbudo,
    RMFiltrosAplicados,
    RMGerencial,
    RMIngresosMes,
    RMMayorCaida,
    RMOfertasDesglose,
    RMOpciones,
    RMTiempoCierre,
    RMVolumenMes,
)
from backend.modules.recruiting.services import AlcanceRecruiting
from backend.modules.usuarios.models import Usuario

ORDEN_ETAPA = {nombre: indice for indice, nombre in enumerate(ETAPAS_PIPELINE)}
ORDEN_ENTREVISTA = ORDEN_ETAPA["Entrevista RRHH"]
ORDEN_OFERTA = ORDEN_ETAPA["Oferta"]
ORDEN_INGRESO = ORDEN_ETAPA["Ingreso"]

# Etapas del embudo: cada una cuenta las postulaciones que alcanzaron esa etapa del Pipeline o una posterior. El flujo
# no tiene retrocesos (solo el reingreso de un descartado a Entrevista RRHH), así que «alcanzó una posterior» implica
# haber pasado por la anterior, salvo los saltos permitidos (Entrevista Cliente → Examen Médico saltea Oferta).
ETAPAS_EMBUDO = (
    ("postulados", "Postulados", "Postulaciones (candidato + búsqueda) iniciadas en el período.", 0),
    (
        "entrevistas",
        "Llegaron a entrevistas",
        "Alcanzaron Entrevista RRHH o una etapa posterior. El sistema no registra si la entrevista se realizó: "
        "cuenta a quien llegó a esa etapa.",
        ORDEN_ENTREVISTA,
    ),
    (
        "ofertas",
        "Ofertas enviadas",
        "Postulaciones con al menos una oferta registrada (Pendiente, Aceptada o Rechazada), contadas una sola vez "
        "aunque tengan más de una. Llegar a la etapa Oferta del Pipeline sin registrar la oferta no cuenta.",
        None,
    ),
    (
        "ingresos",
        "Ingresos",
        "Postulaciones que llegaron a la etapa Ingreso del Pipeline, una por postulación. El sistema no guarda la "
        "fecha real de incorporación a la organización: se usa el momento del pase a Ingreso.",
        ORDEN_INGRESO,
    ),
)

CRITERIO_CIERRE = (
    "Promedio de días calendario entre la apertura de la búsqueda (fecha de creación) y su cierre exitoso: el primer "
    "pase de un candidato a Ingreso registrado en el historial del Pipeline, que la cierra como Ganada. Solo búsquedas "
    "Ganadas, ubicadas en el período por su fecha de cierre; las Canceladas, Suspendidas y abiertas no se promedian. En "
    "la evolución, cada mes, trimestre o año agrupa por la fecha del cierre y promedia los cierres de ese tramo."
)
CRITERIO_EMBUDO = (
    "Cohorte de postulaciones (candidato + búsqueda) iniciadas en el período, contadas una vez cada una. Cada etapa "
    "cuenta las que la alcanzaron alguna vez según el historial de movimientos del Pipeline y la etapa actual: una "
    "postulación descartada o que volvió a una etapa anterior sigue contando en las etapas que alcanzó. Las "
    "postulaciones recientes pueden seguir avanzando, así que la conversión de un período en curso puede subir. Las "
    "ofertas son la excepción: salen de las ofertas registradas, no de la etapa del Pipeline. En la evolución, cada mes, "
    "trimestre o año agrupa por la fecha en que la postulación entró al proceso."
)
CRITERIO_ACEPTACION = (
    "Ofertas aceptadas / total de ofertas enviadas × 100. El período es el de la fecha de envío: una oferta enviada en "
    "noviembre y aceptada en diciembre sigue siendo de noviembre, con su estado de hoy. Cada oferta registrada cuenta "
    "una vez (una postulación puede tener varias) y las pendientes cuentan en el total pero no como aceptadas. Solo "
    "incluye las ofertas registradas en el Pipeline: las anteriores al registro no existen en el sistema."
)
MOTIVO_SIN_OFERTAS = "No hay ofertas enviadas en el período con estos filtros."
DATO_NECESARIO_OFERTAS = (
    "Las ofertas se cargan desde el Pipeline («Registrar oferta»), con su fecha de envío, su resultado (pendiente, "
    "aceptada o rechazada) y la fecha de respuesta."
)
CRITERIO_CANCELACION = (
    "Búsquedas abiertas en el período (fecha de apertura) que hoy están Canceladas o Suspendidas, sobre el total de "
    "búsquedas abiertas en el período × 100. «Suspendida» es el estado del sistema que corresponde a una búsqueda "
    "congelada; cada búsqueda cuenta una sola vez."
)
LIMITACION_CANCELACION = "Se considera el estado actual, no la fecha en que ocurrió el cambio."
CRITERIO_VOLUMEN = (
    "Abiertas: búsquedas por mes de apertura. Cerradas: búsquedas Ganadas por mes del primer pase a Ingreso. "
    "Canceladas y Suspendidas: búsquedas que hoy están en ese estado (cada una en uno solo, nunca en los dos), ubicadas "
    "en el mes de apertura: el sistema no guarda la fecha de la cancelación ni de la suspensión. Las canceladas y "
    "suspendidas también forman parte de las abiertas del mes (son las que se abrieron ese mes)."
)
CRITERIO_INGRESOS = (
    "Personas que pasaron a Ingreso, por mes del primer pase registrado en el historial del Pipeline; cada "
    "postulación (candidato + búsqueda) cuenta una vez."
)
ADVERTENCIA_OFERTAS_HISTORICAS = (
    "{n} de estas postulaciones llegaron a la etapa Oferta (o más allá) sin tener una oferta registrada. Son información "
    "histórica no verificable: no sabemos si se envió una oferta, así que no cuentan como ofertas."
)
ADVERTENCIA_INCONSISTENCIA = (
    "«{etapa}» tiene más postulaciones que «{anterior}». Suele deberse a datos históricos incompletos (por ejemplo, "
    "ingresos de antes de que se registraran las ofertas). Los números se muestran tal cual, sin corregirlos."
)
MOTIVO_EMBUDO_SIN_HISTORIAL = (
    "Las postulaciones del período cambiaron de etapa sin dejar historial de movimientos, así que no se puede saber "
    "qué etapas alcanzaron. Se muestra solo dónde están hoy. Para la conversión hace falta el historial del Pipeline "
    "(recruiting_historial_pipeline), que se registra en cada movimiento."
)


def usa_manager_dashboard(usuario: Usuario) -> bool:
    """Rol Administrador de Dicsys Core: ve el Manager Dashboard (el mismo criterio que require_admin). El rol se lee de
    la base en cada pedido, así que cambiarlo cambia el dashboard sin más."""
    return usuario.rol == "admin"


def _clave_mes(momento: datetime | date) -> str:
    return f"{momento.year:04d}-{momento.month:02d}"


def _pct(parte: int, total: int) -> float | None:
    return round(parte * 100.0 / total, 1) if total else None


def _orden(columna, mapa: dict[str, int]):
    """Posición de la etapa en el flujo (0 = Candidato ... 8 = Ingreso); -1 para Descartados o un nombre desconocido.
    Los nombres de la base se normalizan en Python (acepta los legados: Postulado, Entrevista Técnica...) y la consulta
    usa el resultado como un CASE, así el cálculo sigue en la base."""
    return case(mapa, value=columna, else_=-1) if mapa else literal(-1)


@dataclass(frozen=True)
class _Cierres:
    """Cierres exitosos del período por mes del cierre, y lo que quedó afuera (ver _cierres_por_mes)."""

    por_mes: dict[str, tuple[int, int]] = field(default_factory=dict)  # AAAA-MM -> (cerradas, suma de días)
    inconsistentes: int = 0
    sin_registro: int = 0


class MetricasDashboardService:
    """Métricas del Dashboard de Recruiting de la empresa activa, acotadas a las búsquedas que ve el usuario."""

    @staticmethod
    def obtener(
        db: Session,
        empresa_id: uuid.UUID,
        usuario: Usuario,
        filtros: RecruitingMetricasFiltros,
        hoy: date | None = None,
    ) -> RecruitingMetricas:
        hoy = hoy or fecha_hoy()
        periodo = Periodo.desde_clave(filtros.periodo, hoy)
        alcance = AlcanceRecruiting.de(db, usuario, empresa_id)

        visibles = [
            Solicitud.empresa_id == empresa_id,
            Solicitud.activo.is_(True),
            Solicitud.deleted_at.is_(None),
            *alcance.filtro_busquedas(),
        ]
        filtradas = [*visibles, *condiciones_busqueda(filtros.area, filtros.seniority)]

        mapa = MetricasDashboardService._mapa_etapas(db, empresa_id)
        S = MetricasDashboardService
        primer_dato = S._primer_dato(db, empresa_id, visibles)
        agrupacion = filtros.agrupacion
        cierres = S._cierres_por_mes(db, empresa_id, filtradas, periodo, mapa)
        tiempo_cierre = S._tiempo_cierre(cierres, periodo, hoy, primer_dato, agrupacion)
        notas = [
            "Las fechas se guardan en UTC; algunos movimientos cerca de la medianoche pueden aparecer en el mes "
            "siguiente.",
            "Los candidatos en Blacklist siguen contando según su historial.",
        ]
        if alcance.es_externo:
            notas.insert(0, "Las métricas cubren solo las búsquedas que tenés asignadas.")
        return RecruitingMetricas(
            filtros=RMFiltrosAplicados(
                periodo=periodo.esquema(), area=filtros.area, seniority=filtros.seniority, agrupacion=agrupacion
            ),
            opciones=S._opciones(db, empresa_id, primer_dato, hoy, visibles),
            tiempo_cierre=tiempo_cierre,
            embudo=S._embudo(db, empresa_id, filtradas, periodo, hoy, primer_dato, mapa, agrupacion),
            aceptacion_ofertas=S._aceptacion(db, empresa_id, filtradas, periodo),
            cancelacion=S._cancelacion(db, filtradas, periodo),
            gerencial=(
                S._gerencial(db, empresa_id, filtradas, periodo, hoy, primer_dato, mapa, cierres.por_mes)
                if usa_manager_dashboard(usuario)
                else None
            ),
            notas=notas,
        )

    # ---- etapas --------------------------------------------------------------------------------------------------

    @staticmethod
    def _mapa_etapas(db: Session, empresa_id: uuid.UUID) -> dict[str, int]:
        """Nombre de etapa tal como está en la base → su posición en el flujo. Son pocos nombres distintos."""
        nombres = db.scalars(
            union(
                select(HistorialPipeline.etapa_nueva).where(HistorialPipeline.empresa_id == empresa_id),
                select(HistorialPipeline.etapa_anterior).where(
                    HistorialPipeline.empresa_id == empresa_id, HistorialPipeline.etapa_anterior.isnot(None)
                ),
                select(GestionBusqueda.etapa_actual).where(GestionBusqueda.empresa_id == empresa_id),
            )
        ).all()
        mapa = {}
        for nombre in nombres:
            if nombre is None:
                continue
            orden = ORDEN_ETAPA.get(normalizar_etapa(nombre))
            if orden is not None:
                mapa[nombre] = orden
        return mapa

    # ---- tiempo promedio de cierre -------------------------------------------------------------------------------

    @staticmethod
    def _cierres_por_mes(
        db: Session, empresa_id: uuid.UUID, filtradas: list, periodo: Periodo, mapa: dict[str, int]
    ) -> "_Cierres":
        """Búsquedas Ganadas cuyo cierre (primer pase a Ingreso) cae en el período, por mes del cierre: cuántas y la suma
        de sus días. Es la base del promedio, de su evolución (en cualquier agrupación) y de las cerradas del volumen."""
        nombres_ingreso = [nombre for nombre, orden in mapa.items() if orden == ORDEN_INGRESO]
        ganada = func.lower(func.trim(Solicitud.estado)) == "ganada"

        sin_registro = db.scalar(
            select(func.count())
            .select_from(Solicitud)
            .where(
                *filtradas,
                ganada,
                ~exists().where(
                    HistorialPipeline.empresa_id == empresa_id,
                    HistorialPipeline.oportunidad_id == Solicitud.id,
                    HistorialPipeline.etapa_nueva.in_(nombres_ingreso),
                ),
            )
        )

        por_mes: dict[str, tuple[int, int]] = {}
        inconsistentes = 0
        if nombres_ingreso:
            cierres = (
                select(
                    HistorialPipeline.oportunidad_id.label("oportunidad_id"),
                    func.min(HistorialPipeline.created_at).label("cierre"),
                )
                .where(HistorialPipeline.empresa_id == empresa_id, HistorialPipeline.etapa_nueva.in_(nombres_ingreso))
                .group_by(HistorialPipeline.oportunidad_id)
                .subquery()
            )
            dias = cast(cierres.c.cierre, Date) - Solicitud.fecha_creacion
            mes = func.date_trunc("month", cierres.c.cierre)
            filas = db.execute(
                select(
                    mes.label("mes"),
                    func.count().filter(dias >= 0).label("cerradas"),
                    func.coalesce(func.sum(dias).filter(dias >= 0), 0).label("dias"),
                    func.count().filter(dias < 0).label("inconsistentes"),
                )
                .select_from(Solicitud)
                .join(cierres, cierres.c.oportunidad_id == Solicitud.id)
                .where(*filtradas, ganada, *periodo.condicion(cierres.c.cierre))
                .group_by(mes)
            ).all()
            for fila in filas:
                por_mes[_clave_mes(fila.mes)] = (fila.cerradas, int(fila.dias))
                inconsistentes += fila.inconsistentes
        return _Cierres(por_mes=por_mes, inconsistentes=inconsistentes, sin_registro=sin_registro or 0)

    @staticmethod
    def _tiempo_cierre(
        cierres: "_Cierres", periodo: Periodo, hoy: date, primer_dato: date | None, agrupacion: str
    ) -> RMTiempoCierre:
        def promedio(cerradas: int, dias: int) -> float | None:
            return round(dias / cerradas, 1) if cerradas else None

        # La evolución agrupa los cierres por la fecha del cierre (mes, trimestre o año) y promedia los de cada tramo
        por_grupo: dict[str, tuple[int, int]] = {}
        for mes, (cerradas, dias) in cierres.por_mes.items():
            clave = clave_agrupada(mes, agrupacion)
            anteriores = por_grupo.get(clave, (0, 0))
            por_grupo[clave] = (anteriores[0] + cerradas, anteriores[1] + dias)

        cerradas = sum(c for c, _ in cierres.por_mes.values())
        return RMTiempoCierre(
            busquedas_cerradas=cerradas,
            promedio_dias=promedio(cerradas, sum(d for _, d in cierres.por_mes.values())),
            ganadas_sin_registro_de_cierre=cierres.sin_registro,
            cierres_inconsistentes=cierres.inconsistentes,
            evolucion=[
                RMCierreMes(mes=clave, busquedas_cerradas=c, promedio_dias=promedio(c, d))
                for clave in agrupar_meses(periodo.meses(hoy, primer_dato), agrupacion)
                for c, d in [por_grupo.get(clave, (0, 0))]
            ],
            criterio=CRITERIO_CIERRE,
        )

    # ---- embudo de conversión ------------------------------------------------------------------------------------

    @staticmethod
    def _embudo(
        db: Session,
        empresa_id: uuid.UUID,
        filtradas: list,
        periodo: Periodo,
        hoy: date,
        primer_dato: date | None,
        mapa: dict[str, int],
        agrupacion: str = "mes",
    ) -> RMEmbudo:
        # Etapa más avanzada que registra el historial para cada postulación (agrupado: una fila por candidato y
        # búsqueda, así el join no duplica). Se mira también la etapa anterior de cada movimiento: la de un descarte
        # es la etapa en la que estaba el candidato.
        historial = (
            select(
                HistorialPipeline.oportunidad_id.label("oportunidad_id"),
                HistorialPipeline.candidato_id.label("candidato_id"),
                func.max(
                    func.greatest(
                        _orden(HistorialPipeline.etapa_nueva, mapa), _orden(HistorialPipeline.etapa_anterior, mapa)
                    )
                ).label("maxima"),
            )
            .where(HistorialPipeline.empresa_id == empresa_id)
            .group_by(HistorialPipeline.oportunidad_id, HistorialPipeline.candidato_id)
            .subquery()
        )
        # Estado de la oferta más reciente de cada postulación (una fila por candidato y búsqueda, sin duplicar el join)
        ofertas = (
            select(Oferta.oportunidad_id.label("oportunidad_id"), Oferta.candidato_id.label("candidato_id"), Oferta.estado.label("estado"))
            .where(Oferta.empresa_id == empresa_id, Oferta.deleted_at.is_(None))
            .distinct(Oferta.oportunidad_id, Oferta.candidato_id)
            .order_by(Oferta.oportunidad_id, Oferta.candidato_id, Oferta.fecha_envio.desc(), Oferta.created_at.desc())
            .subquery()
        )
        actual = _orden(GestionBusqueda.etapa_actual, mapa)
        # Sin historial, solo es confiable la postulación que nunca se movió (sigue en Candidato). Si cambió de etapa
        # sin dejar movimientos, no se sabe qué alcanzó: queda fuera de la conversión y se informa.
        confiable = or_(historial.c.maxima.isnot(None), actual == 0)
        alcanzada = func.greatest(func.coalesce(historial.c.maxima, 0), actual)
        mes = func.date_trunc("month", GestionBusqueda.created_at)
        cohorte = [
            *filtradas,
            GestionBusqueda.empresa_id == empresa_id,
            GestionBusqueda.activo.is_(True),
            GestionBusqueda.deleted_at.is_(None),
            Candidato.deleted_at.is_(None),
            *periodo.condicion(GestionBusqueda.created_at),
        ]

        def alcanzaron(orden: int):
            return func.count().filter(and_(confiable, alcanzada >= orden))

        filas = db.execute(
            select(
                mes.label("mes"),
                func.count().label("total"),
                func.count().filter(confiable).label("postulados"),
                alcanzaron(ORDEN_ENTREVISTA).label("entrevistas"),
                func.count().filter(and_(confiable, ofertas.c.estado.isnot(None))).label("ofertas"),
                func.count().filter(and_(confiable, ofertas.c.estado == "Pendiente")).label("ofertas_pendientes"),
                func.count().filter(and_(confiable, ofertas.c.estado == "Aceptada")).label("ofertas_aceptadas"),
                func.count().filter(and_(confiable, ofertas.c.estado == "Rechazada")).label("ofertas_rechazadas"),
                # Llegaron a la etapa Oferta (o más) sin oferta registrada: histórico no verificable
                func.count()
                .filter(and_(confiable, ofertas.c.estado.is_(None), alcanzada >= ORDEN_OFERTA))
                .label("historicas_sin_oferta"),
                alcanzaron(ORDEN_INGRESO).label("ingresos"),
            )
            .select_from(GestionBusqueda)
            .join(Solicitud, Solicitud.id == GestionBusqueda.oportunidad_id)
            .join(Candidato, Candidato.id == GestionBusqueda.candidato_id)
            .outerjoin(
                historial,
                and_(
                    historial.c.oportunidad_id == GestionBusqueda.oportunidad_id,
                    historial.c.candidato_id == GestionBusqueda.candidato_id,
                ),
            )
            .outerjoin(
                ofertas,
                and_(
                    ofertas.c.oportunidad_id == GestionBusqueda.oportunidad_id,
                    ofertas.c.candidato_id == GestionBusqueda.candidato_id,
                ),
            )
            .where(*cohorte)
            .group_by(mes)
        ).all()

        distribucion = db.execute(
            select(GestionBusqueda.etapa_actual, GestionBusqueda.estado, func.count().label("cantidad"))
            .select_from(GestionBusqueda)
            .join(Solicitud, Solicitud.id == GestionBusqueda.oportunidad_id)
            .join(Candidato, Candidato.id == GestionBusqueda.candidato_id)
            .where(*cohorte)
            .group_by(GestionBusqueda.etapa_actual, GestionBusqueda.estado)
        ).all()

        por_mes = {_clave_mes(f.mes): f for f in filas}
        total = sum(f.total for f in filas)
        totales = {
            clave: sum(getattr(f, clave) for f in filas)
            for clave in (
                *(c for c, *_ in ETAPAS_EMBUDO),
                "ofertas_pendientes",
                "ofertas_aceptadas",
                "ofertas_rechazadas",
                "historicas_sin_oferta",
            )
        }
        sin_historial = total - totales["postulados"]
        disponible = not (total and not totales["postulados"])

        etapas: list[RMEtapaEmbudo] = []
        mayor: RMMayorCaida | None = None
        advertencias: list[str] = []
        if disponible:
            if totales["historicas_sin_oferta"]:
                advertencias.append(ADVERTENCIA_OFERTAS_HISTORICAS.format(n=totales["historicas_sin_oferta"]))
            anterior = None
            for clave, nombre, descripcion, _ in ETAPAS_EMBUDO:
                cantidad = totales[clave]
                etapa = RMEtapaEmbudo(
                    clave=clave,
                    nombre=nombre,
                    descripcion=descripcion,
                    cantidad=cantidad,
                    porcentaje_del_inicio=_pct(cantidad, totales["postulados"]),
                )
                if anterior is not None:
                    etapa.conversion_desde_anterior = _pct(cantidad, anterior.cantidad)
                    if cantidad > anterior.cantidad:
                        # Inconsistencia (típica en datos históricos): se muestran los números reales, sin pérdida
                        advertencias.append(ADVERTENCIA_INCONSISTENCIA.format(etapa=nombre, anterior=anterior.nombre))
                    else:
                        etapa.perdidas_desde_anterior = anterior.cantidad - cantidad
                        etapa.perdida_desde_anterior = _pct(anterior.cantidad - cantidad, anterior.cantidad)
                        perdida = etapa.perdida_desde_anterior
                        if perdida and (mayor is None or perdida > mayor.perdida_porcentaje):
                            mayor = RMMayorCaida(
                                desde=anterior.nombre,
                                hasta=nombre,
                                perdida_porcentaje=perdida,
                                perdidas=etapa.perdidas_desde_anterior,
                            )
                etapas.append(etapa)
                anterior = etapa

        return RMEmbudo(
            conversion_disponible=disponible,
            motivo_no_disponible=None if disponible else MOTIVO_EMBUDO_SIN_HISTORIAL,
            postulaciones=total,
            postulaciones_sin_historial=sin_historial,
            etapas=etapas,
            mayor_caida=mayor,
            conversion_total=_pct(totales["ingresos"], totales["postulados"]) if disponible else None,
            ingresos=totales["ingresos"] if disponible else 0,
            ofertas_desglose=RMOfertasDesglose(
                pendientes=totales["ofertas_pendientes"],
                aceptadas=totales["ofertas_aceptadas"],
                rechazadas=totales["ofertas_rechazadas"],
            )
            if disponible
            else RMOfertasDesglose(),
            ofertas_historicas_sin_registro=totales["historicas_sin_oferta"] if disponible else 0,
            advertencias=advertencias,
            distribucion_actual=MetricasDashboardService._distribucion(distribucion) if total else [],
            # Cada mes, trimestre o año suma las postulaciones que entraron al proceso en ese tramo (la cohorte)
            evolucion=[
                RMEmbudoMes(
                    mes=grupo,
                    **{
                        c: sum(getattr(f, c) for m, f in por_mes.items() if clave_agrupada(m, agrupacion) == grupo)
                        for c, *_ in ETAPAS_EMBUDO
                    },
                )
                for grupo in agrupar_meses(periodo.meses(hoy, primer_dato), agrupacion)
            ]
            if disponible
            else [],
            criterio=CRITERIO_EMBUDO,
        )

    @staticmethod
    def _distribucion(filas) -> list[RMDistribucionEtapa]:
        """Etapa actual de las postulaciones, en el orden del flujo y con Descartados al final (incluye las vacías)."""
        cantidades = {nombre: 0 for nombre in (*ETAPAS_PIPELINE, ETAPA_DESCARTE)}
        for etapa, estado, cantidad in filas:
            nombre = normalizar_etapa(etapa)
            if (estado or "").strip().lower() == "descartado":
                nombre = ETAPA_DESCARTE
            cantidades[nombre] = cantidades.get(nombre, 0) + cantidad
        return [RMDistribucionEtapa(etapa=nombre, cantidad=cantidad) for nombre, cantidad in cantidades.items()]

    # ---- aceptación de ofertas -----------------------------------------------------------------------------------

    @staticmethod
    def _aceptacion(db: Session, empresa_id: uuid.UUID, filtradas: list, periodo: Periodo) -> RMAceptacionOfertas:
        """Ofertas enviadas en el período (por fecha de envío) de las búsquedas filtradas, con su estado de hoy. Cada
        registro vigente de recruiting_ofertas cuenta una vez; las dadas de baja no cuentan."""
        total, aceptadas, pendientes, rechazadas = db.execute(
            select(
                func.count(),
                func.count().filter(Oferta.estado == "Aceptada"),
                func.count().filter(Oferta.estado == "Pendiente"),
                func.count().filter(Oferta.estado == "Rechazada"),
            )
            .select_from(Oferta)
            .join(Solicitud, Solicitud.id == Oferta.oportunidad_id)
            .where(
                Oferta.empresa_id == empresa_id,
                Oferta.deleted_at.is_(None),
                *filtradas,
                *periodo.condicion(Oferta.fecha_envio),
            )
        ).one()
        return RMAceptacionOfertas(
            disponible=total > 0,
            tasa=_pct(aceptadas, total),
            ofertas_realizadas=total,
            ofertas_aceptadas=aceptadas,
            ofertas_pendientes=pendientes,
            ofertas_rechazadas=rechazadas,
            motivo_no_disponible=None if total else MOTIVO_SIN_OFERTAS,
            dato_necesario=None if total else DATO_NECESARIO_OFERTAS,
            criterio=CRITERIO_ACEPTACION,
        )

    # ---- cancelación ---------------------------------------------------------------------------------------------

    @staticmethod
    def _cancelacion(db: Session, filtradas: list, periodo: Periodo) -> RMCancelacion:
        estado = func.lower(func.trim(Solicitud.estado))
        abiertas, canceladas, suspendidas = db.execute(
            select(
                func.count(),
                func.count().filter(estado == "cancelada"),
                func.count().filter(estado == "suspendida"),
            ).where(*filtradas, *periodo.condicion(Solicitud.fecha_creacion))
        ).one()
        return RMCancelacion(
            busquedas_abiertas=abiertas,
            canceladas=canceladas,
            suspendidas=suspendidas,
            tasa=_pct(canceladas + suspendidas, abiertas),
            historica_disponible=False,
            limitacion=LIMITACION_CANCELACION,
            criterio=CRITERIO_CANCELACION,
        )

    # ---- sección gerencial ---------------------------------------------------------------------------------------

    @staticmethod
    def _gerencial(
        db: Session,
        empresa_id: uuid.UUID,
        filtradas: list,
        periodo: Periodo,
        hoy: date,
        primer_dato: date | None,
        mapa: dict[str, int],
        cierres_por_mes: dict[str, tuple[int, int]],
    ) -> RMGerencial:
        """Volumen de búsquedas e ingresos por mes. Las cerradas salen de los cierres del tiempo de cierre (mismo
        criterio); abiertas, canceladas, suspendidas e ingresos, de una consulta agregada cada uno."""
        mes_apertura = func.date_trunc("month", Solicitud.fecha_creacion)
        estado = func.lower(func.trim(Solicitud.estado))
        aperturas = {
            _clave_mes(f.mes): f
            for f in db.execute(
                select(
                    mes_apertura.label("mes"),
                    func.count().label("abiertas"),
                    func.count().filter(estado == "cancelada").label("canceladas"),
                    func.count().filter(estado == "suspendida").label("suspendidas"),
                )
                .where(*filtradas, *periodo.condicion(Solicitud.fecha_creacion))
                .group_by(mes_apertura)
            ).all()
        }

        ingresos: dict[str, int] = {}
        nombres_ingreso = [nombre for nombre, orden in mapa.items() if orden == ORDEN_INGRESO]
        if nombres_ingreso:
            primeros = (
                select(func.min(HistorialPipeline.created_at).label("ingreso"))
                .join(Solicitud, Solicitud.id == HistorialPipeline.oportunidad_id)
                .where(
                    HistorialPipeline.empresa_id == empresa_id,
                    HistorialPipeline.etapa_nueva.in_(nombres_ingreso),
                    *filtradas,
                )
                .group_by(HistorialPipeline.oportunidad_id, HistorialPipeline.candidato_id)
                .subquery()
            )
            mes_ingreso = func.date_trunc("month", primeros.c.ingreso)
            ingresos = {
                _clave_mes(f.mes): f.ingresos
                for f in db.execute(
                    select(mes_ingreso.label("mes"), func.count().label("ingresos"))
                    .select_from(primeros)
                    .where(*periodo.condicion(primeros.c.ingreso))
                    .group_by(mes_ingreso)
                ).all()
            }

        cerradas = {mes: c for mes, (c, _) in cierres_por_mes.items()}
        meses = periodo.meses(hoy, primer_dato)
        return RMGerencial(
            volumen=[
                RMVolumenMes(
                    mes=clave,
                    abiertas=aperturas[clave].abiertas if clave in aperturas else 0,
                    cerradas=cerradas.get(clave, 0),
                    canceladas=aperturas[clave].canceladas if clave in aperturas else 0,
                    suspendidas=aperturas[clave].suspendidas if clave in aperturas else 0,
                )
                for clave in meses
            ],
            ingresos=[RMIngresosMes(mes=clave, ingresos=ingresos.get(clave, 0)) for clave in meses],
            criterio_volumen=CRITERIO_VOLUMEN,
            criterio_ingresos=CRITERIO_INGRESOS,
        )

    # ---- opciones de los filtros ---------------------------------------------------------------------------------

    @staticmethod
    def _primer_dato(db: Session, empresa_id: uuid.UUID, visibles: list) -> date | None:
        """Fecha del primer dato que ve el usuario (apertura de búsqueda o postulación): desde ahí van los años del
        filtro y los meses de los gráficos con «Todos los años»."""
        primera_busqueda, primera_postulacion = db.execute(
            select(
                select(func.min(Solicitud.fecha_creacion)).where(*visibles).scalar_subquery(),
                # solo postulaciones de búsquedas que el usuario ve (el EXTERNOS, las asignadas)
                select(func.min(GestionBusqueda.created_at))
                .join(Solicitud, Solicitud.id == GestionBusqueda.oportunidad_id)
                .where(GestionBusqueda.empresa_id == empresa_id, *visibles)
                .scalar_subquery(),
            )
        ).one()
        fechas = [f.date() if isinstance(f, datetime) else f for f in (primera_busqueda, primera_postulacion) if f]
        return min(fechas, default=None)

    @staticmethod
    def _opciones(
        db: Session, empresa_id: uuid.UUID, primer_dato: date | None, hoy: date, visibles: list
    ) -> RMOpciones:
        """Áreas, niveles del catálogo de seniority y años con datos. Las áreas son los departamentos de Nómina de la
        empresa activa más las que figuran en las búsquedas que el usuario ve y no tienen departamento equivalente (el
        área de una búsqueda es texto libre): así ninguna búsqueda queda fuera del filtro. Dos escrituras de la misma
        área (mayúsculas, tildes o espacios) son una sola opción; áreas distintas, como «Operaciones» y «Operaciones /
        IT», no se unen. No dependen del período."""
        nombre = func.trim(Departamento.nombre)
        departamentos = db.scalars(
            select(nombre)
            .where(Departamento.empresa_id == empresa_id, Departamento.deleted_at.is_(None), nombre != "")
            .distinct()
        ).all()
        de_busquedas = db.scalars(
            select(texto_area(Solicitud.area)).where(*visibles, Solicitud.area.isnot(None)).distinct()
        ).all()
        por_clave: dict[str, str] = {}
        # Primero los departamentos (su escritura manda) y después lo que solo aparece en las búsquedas
        for texto in (*sorted(departamentos), *sorted(de_busquedas)):
            limpio = " ".join(texto.split())
            if limpio:
                por_clave.setdefault(clave_area_texto(limpio), limpio)
        areas = [por_clave[clave] for clave in sorted(por_clave)]
        # Catálogo global (sin empresa_id), en su orden: Trainee, Junior, Semi Senior, Senior
        seniorities = list(
            db.scalars(select(RecruitingNivelSeniority.nombre).order_by(RecruitingNivelSeniority.id)).all()
        )
        desde = max(ANIO_MINIMO_PERIODO, min(primer_dato.year if primer_dato else hoy.year, hoy.year))
        return RMOpciones(areas=areas, seniorities=seniorities, anios=list(range(desde, hoy.year + 1)))
