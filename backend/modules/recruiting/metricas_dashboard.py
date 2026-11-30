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
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import Date, and_, case, cast, exists, func, literal, or_, select, union
from sqlalchemy.orm import Session

from backend.modules.nomina.models import Departamento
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
    PATRON_PERIODO,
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
    RMPeriodo,
    RMTiempoCierre,
    RMVolumenMes,
)
from backend.modules.recruiting.services import AlcanceRecruiting
from backend.modules.usuarios.models import Usuario

MESES = (
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
)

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
    "Ganadas, ubicadas en el período por su fecha de cierre; las Canceladas, Suspendidas y abiertas no se promedian."
)
CRITERIO_EMBUDO = (
    "Cohorte de postulaciones (candidato + búsqueda) iniciadas en el período, contadas una vez cada una. Cada etapa "
    "cuenta las que la alcanzaron alguna vez según el historial de movimientos del Pipeline y la etapa actual: una "
    "postulación descartada o que volvió a una etapa anterior sigue contando en las etapas que alcanzó. Las "
    "postulaciones recientes pueden seguir avanzando, así que la conversión de un período en curso puede subir. Las "
    "ofertas son la excepción: salen de las ofertas registradas, no de la etapa del Pipeline."
)
CRITERIO_ACEPTACION = "Ofertas aceptadas / ofertas realizadas en el período × 100 (las pendientes de respuesta cuentan en el denominador)."
MOTIVO_SIN_OFERTAS = (
    "Todavía no se calcula: el registro de ofertas es reciente y las ofertas anteriores no quedaron registradas, así "
    "que no hay base confiable para medir cuántas se aceptan."
)
DATO_NECESARIO_OFERTAS = (
    "Se cargan desde el Pipeline («Registrar oferta»), con su fecha de envío, su resultado (pendiente, aceptada o "
    "rechazada) y la fecha de respuesta. El indicador va a medirse cuando haya ofertas registradas suficientes."
)
CRITERIO_CANCELACION = (
    "Búsquedas abiertas en el período (fecha de apertura) que hoy están Canceladas o Suspendidas, sobre el total de "
    "búsquedas abiertas en el período × 100. «Suspendida» es el estado del sistema que corresponde a una búsqueda "
    "congelada; cada búsqueda cuenta una sola vez."
)
LIMITACION_CANCELACION = "Se considera el estado actual, no la fecha en que ocurrió el cambio."
CRITERIO_VOLUMEN = (
    "Abiertas: búsquedas por mes de apertura. Cerradas: búsquedas Ganadas por mes del primer pase a Ingreso. "
    "Canceladas: búsquedas que hoy están Canceladas, ubicadas en el mes de apertura (el sistema no guarda la fecha "
    "de la cancelación)."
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


@dataclass(frozen=True)
class Periodo:
    """Mes, trimestre o año (todos los meses) de un año concreto o de todos los años (anio None): «Noviembre + Todos
    los años» son todos los noviembres y «Todos los meses + Todos los años», todo el historial."""

    tipo: str  # mes, trimestre o anio
    anio: int | None
    numero: int | None

    @classmethod
    def desde_clave(cls, clave: str | None, hoy: date) -> "Periodo":
        """2026-11 (mes), 2026-T4 (trimestre), 2026 (año), con TODOS en lugar del año para todos los años; sin clave,
        el mes de hoy. El esquema ya validó el formato."""
        coincidencia = PATRON_PERIODO.match(clave.upper()) if clave else None
        if not coincidencia:
            return cls("mes", hoy.year, hoy.month)
        anio = None if coincidencia["anio"] == "TODOS" else int(coincidencia["anio"])
        if coincidencia["mes"]:
            return cls("mes", anio, int(coincidencia["mes"]))
        if coincidencia["trimestre"]:
            return cls("trimestre", anio, int(coincidencia["trimestre"]))
        return cls("anio", anio, None)

    @property
    def meses_del_anio(self) -> tuple[int, ...]:
        if self.tipo == "mes":
            return (self.numero,)
        if self.tipo == "trimestre":
            primer_mes = (self.numero - 1) * 3 + 1
            return tuple(range(primer_mes, primer_mes + 3))
        return tuple(range(1, 13))

    @property
    def desde(self) -> date | None:
        return date(self.anio, self.meses_del_anio[0], 1) if self.anio is not None else None

    @property
    def hasta(self) -> date | None:
        """Último día del período, inclusive."""
        return _ultimo_dia(self.anio, self.meses_del_anio[-1]) if self.anio is not None else None

    @property
    def clave(self) -> str:
        anio = f"{self.anio:04d}" if self.anio is not None else "todos"
        if self.tipo == "mes":
            return f"{anio}-{self.numero:02d}"
        if self.tipo == "trimestre":
            return f"{anio}-T{self.numero}"
        return anio

    @property
    def etiqueta(self) -> str:
        de = f"de {self.anio}" if self.anio is not None else "de todos los años"
        if self.tipo == "mes":
            return f"{MESES[self.numero - 1]} {de}"
        if self.tipo == "trimestre":
            return f"{self.numero}.º trimestre {de}"
        return f"Año {self.anio}" if self.anio is not None else "Todo el historial"

    def condicion(self, columna) -> list:
        """Filtro del período sobre una fecha: el rango del año elegido o, con todos los años, el mes del año (sin
        filtro para todo el historial). Sirve para columnas Date y DateTime."""
        if self.anio is not None:
            return [
                columna >= datetime.combine(self.desde, time.min),
                columna < datetime.combine(self.hasta + timedelta(days=1), time.min),
            ]
        if self.tipo == "anio":
            return []
        return [func.extract("month", columna).in_(self.meses_del_anio)]

    def meses(self, hoy: date, primer_dato: date | None) -> list[str]:
        """Meses del período (AAAA-MM) hasta el de hoy: los futuros no tienen datos que mostrar. Con todos los años,
        desde el mes del primer dato (sin datos, desde el de hoy)."""
        if self.anio is not None:
            actual, hasta = self.desde, self.hasta
        else:
            actual, hasta = (primer_dato or hoy).replace(day=1), hoy
        meses = []
        while actual <= hasta and (actual.year, actual.month) <= (hoy.year, hoy.month):
            if actual.month in self.meses_del_anio:
                meses.append(f"{actual.year:04d}-{actual.month:02d}")
            actual = date(actual.year + actual.month // 12, actual.month % 12 + 1, 1)
        return meses

    def esquema(self) -> RMPeriodo:
        return RMPeriodo(
            clave=self.clave,
            tipo=self.tipo,
            anio=self.anio,
            numero=self.numero,
            etiqueta=self.etiqueta,
            desde=self.desde,
            hasta=self.hasta,
        )


def _ultimo_dia(anio: int, mes: int) -> date:
    return date(anio + mes // 12, mes % 12 + 1, 1) - timedelta(days=1)


def _clave_mes(momento: datetime | date) -> str:
    return f"{momento.year:04d}-{momento.month:02d}"


def _pct(parte: int, total: int) -> float | None:
    return round(parte * 100.0 / total, 1) if total else None


def _texto_area(columna):
    """El área sin espacios de más (al principio, al final ni repetidos en el medio)."""
    return func.regexp_replace(func.trim(columna), r"\s+", " ", "g")


def _clave_area(columna):
    """Clave para comparar áreas: la búsqueda guarda el área como texto libre (sin clave foránea a los departamentos),
    así que «Administración», « administracion » y «ADMINISTRACION» son la misma. Ignora espacios, mayúsculas y
    tildes."""
    return func.translate(func.lower(_texto_area(columna)), "áéíóúü", "aeiouu")


def _orden(columna, mapa: dict[str, int]):
    """Posición de la etapa en el flujo (0 = Candidato ... 8 = Ingreso); -1 para Descartados o un nombre desconocido.
    Los nombres de la base se normalizan en Python (acepta los legados: Postulado, Entrevista Técnica...) y la consulta
    usa el resultado como un CASE, así el cálculo sigue en la base."""
    return case(mapa, value=columna, else_=-1) if mapa else literal(-1)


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
        filtradas = list(visibles)
        if filtros.area:
            filtradas.append(_clave_area(Solicitud.area) == _clave_area(literal(filtros.area)))
        if filtros.seniority:
            # La búsqueda guarda el nombre del nivel del catálogo (recruiting_niveles_seniority), sin clave foránea
            filtradas.append(func.lower(func.trim(Solicitud.seniority)) == filtros.seniority.lower())

        mapa = MetricasDashboardService._mapa_etapas(db, empresa_id)
        S = MetricasDashboardService
        primer_dato = S._primer_dato(db, empresa_id, visibles)
        tiempo_cierre = S._tiempo_cierre(db, empresa_id, filtradas, periodo, hoy, primer_dato, mapa)
        notas = [
            "Las fechas se guardan en UTC; algunos movimientos cerca de la medianoche pueden aparecer en el mes "
            "siguiente.",
            "Los candidatos en Blacklist siguen contando según su historial.",
        ]
        if alcance.es_externo:
            notas.insert(0, "Las métricas cubren solo las búsquedas que tenés asignadas.")
        return RecruitingMetricas(
            filtros=RMFiltrosAplicados(periodo=periodo.esquema(), area=filtros.area, seniority=filtros.seniority),
            opciones=S._opciones(db, empresa_id, primer_dato, hoy),
            tiempo_cierre=tiempo_cierre,
            embudo=S._embudo(db, empresa_id, filtradas, periodo, hoy, primer_dato, mapa),
            aceptacion_ofertas=RMAceptacionOfertas(
                disponible=False,
                motivo_no_disponible=MOTIVO_SIN_OFERTAS,
                dato_necesario=DATO_NECESARIO_OFERTAS,
                criterio=CRITERIO_ACEPTACION,
            ),
            cancelacion=S._cancelacion(db, filtradas, periodo),
            gerencial=(
                S._gerencial(db, empresa_id, filtradas, periodo, hoy, primer_dato, mapa, tiempo_cierre)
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
    def _tiempo_cierre(
        db: Session,
        empresa_id: uuid.UUID,
        filtradas: list,
        periodo: Periodo,
        hoy: date,
        primer_dato: date | None,
        mapa: dict[str, int],
    ) -> RMTiempoCierre:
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

        def promedio(cerradas: int, dias: int) -> float | None:
            return round(dias / cerradas, 1) if cerradas else None

        cerradas = sum(c for c, _ in por_mes.values())
        return RMTiempoCierre(
            busquedas_cerradas=cerradas,
            promedio_dias=promedio(cerradas, sum(d for _, d in por_mes.values())),
            ganadas_sin_registro_de_cierre=sin_registro or 0,
            cierres_inconsistentes=inconsistentes,
            evolucion=[
                RMCierreMes(mes=clave, busquedas_cerradas=c, promedio_dias=promedio(c, d))
                for clave in periodo.meses(hoy, primer_dato)
                for c, d in [por_mes.get(clave, (0, 0))]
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
            evolucion=[
                RMEmbudoMes(
                    mes=clave,
                    **{c: (getattr(por_mes[clave], c) if clave in por_mes else 0) for c, *_ in ETAPAS_EMBUDO},
                )
                for clave in periodo.meses(hoy, primer_dato)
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
        tiempo_cierre: RMTiempoCierre,
    ) -> RMGerencial:
        """Volumen de búsquedas e ingresos por mes. Las cerradas salen de la evolución del tiempo de cierre (mismo
        criterio); abiertas, canceladas e ingresos, de una consulta agregada cada uno."""
        mes_apertura = func.date_trunc("month", Solicitud.fecha_creacion)
        estado = func.lower(func.trim(Solicitud.estado))
        aperturas = {
            _clave_mes(f.mes): f
            for f in db.execute(
                select(
                    mes_apertura.label("mes"),
                    func.count().label("abiertas"),
                    func.count().filter(estado == "cancelada").label("canceladas"),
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

        cerradas = {m.mes: m.busquedas_cerradas for m in tiempo_cierre.evolucion}
        meses = periodo.meses(hoy, primer_dato)
        return RMGerencial(
            volumen=[
                RMVolumenMes(
                    mes=clave,
                    abiertas=aperturas[clave].abiertas if clave in aperturas else 0,
                    cerradas=cerradas.get(clave, 0),
                    canceladas=aperturas[clave].canceladas if clave in aperturas else 0,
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
    def _opciones(db: Session, empresa_id: uuid.UUID, primer_dato: date | None, hoy: date) -> RMOpciones:
        """Áreas (departamentos de Nómina de la empresa activa), los niveles del catálogo de seniority y los años con
        datos. Las áreas no dependen del período ni del alcance: son el catálogo de la empresa."""
        nombre = func.trim(Departamento.nombre)
        areas = list(
            db.scalars(
                select(nombre)
                .where(Departamento.empresa_id == empresa_id, Departamento.deleted_at.is_(None), nombre != "")
                .distinct()
                .order_by(nombre)
            ).all()
        )
        # Catálogo global (sin empresa_id), en su orden: Trainee, Junior, Semi Senior, Senior
        seniorities = list(
            db.scalars(select(RecruitingNivelSeniority.nombre).order_by(RecruitingNivelSeniority.id)).all()
        )
        desde = max(ANIO_MINIMO_PERIODO, min(primer_dato.year if primer_dato else hoy.year, hoy.year))
        return RMOpciones(areas=areas, seniorities=seniorities, anios=list(range(desde, hoy.year + 1)))
