"""Métricas del Dashboard de Recruiting: tiempo de cierre, embudo de conversión, aceptación de ofertas y cancelación de
búsquedas, por período (mes, trimestre o año), área y seniority. Las vistas operativa y gerencial usan esta misma
respuesta: la gerencial resume, no recalcula.

Fuentes (sin cambios de esquema):
- Búsquedas: recruiting_oportunidades (fecha_creacion = apertura, estado, area, seniority).
- Postulaciones: recruiting_gestionBusqueda, una fila por candidato y búsqueda (restricción única), así que contar filas
  es contar postulaciones únicas.
- Movimientos: recruiting_historial_pipeline. Cada cambio de etapa deja su fila y el pase a Ingreso cierra la búsqueda
  como Ganada en la misma transacción.

Todo se agrega en la base con un número fijo de consultas (sin N+1). Las fechas son UTC, como fecha_creacion y los
filtros de fecha del Manager Dashboard.

Acceso: el ítem recruiting.dashboard (lo exige el router) y el alcance de siempre (AlcanceRecruiting: EXTERNOS solo
ve sus búsquedas asignadas). La cuenta admin@admin.com usa el Manager Dashboard y no este (403).
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from fastapi import HTTPException
from sqlalchemy import Date, and_, case, cast, exists, func, literal, or_, select, union
from sqlalchemy.orm import Session

from backend.modules.recruiting.manager_dashboard import ETAPA_DESCARTE, ETAPAS_PIPELINE, normalizar_etapa
from backend.modules.recruiting.models import (
    Candidato,
    GestionBusqueda,
    HistorialPipeline,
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
    RMMayorCaida,
    RMOpciones,
    RMPeriodo,
    RMTiempoCierre,
)
from backend.modules.recruiting.services import AlcanceRecruiting
from backend.modules.usuarios.models import Usuario

# La única cuenta que no usa este dashboard: entra al Manager Dashboard (decisión del 2026-11-26)
EMAIL_MANAGER_DASHBOARD = "admin@admin.com"
MENSAJE_CUENTA_MANAGER = "Esta cuenta usa el Manager Dashboard de Recruiting."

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
    ("entrevistas", "Entrevistas", "Alcanzaron Entrevista RRHH o una etapa posterior.", ORDEN_ENTREVISTA),
    (
        "ofertas",
        "Ofertas",
        "Alcanzaron la etapa final del proceso: Oferta, Examen Médico Preocupacional o Ingreso (el Pipeline permite "
        "pasar de Entrevista Cliente a Examen Médico sin la etapa Oferta).",
        ORDEN_OFERTA,
    ),
    ("ingresos", "Ingresos", "Alcanzaron Ingreso.", ORDEN_INGRESO),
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
    "postulaciones recientes pueden seguir avanzando, así que la conversión de un período en curso puede subir."
)
CRITERIO_ACEPTACION = "Ofertas aceptadas / ofertas realizadas en el período × 100 (las pendientes de respuesta cuentan en el denominador)."
MOTIVO_SIN_OFERTAS = (
    "El sistema no registra ofertas: no guarda cuándo se realizó una oferta ni su resultado (aceptada, rechazada o "
    "pendiente). La etapa «Oferta» del Pipeline no equivale a una oferta formal: no es obligatoria (se puede pasar de "
    "Entrevista Cliente a Examen Médico Preocupacional) y no registra la respuesta del candidato."
)
DATO_NECESARIO_OFERTAS = (
    "Un registro por oferta realizada, vinculado a la postulación (candidato + búsqueda), con la fecha de la oferta, "
    "su resultado (pendiente, aceptada o rechazada) y la fecha de respuesta."
)
CRITERIO_CANCELACION = (
    "Búsquedas abiertas en el período (fecha de apertura) que hoy están Canceladas o Suspendidas, sobre el total de "
    "búsquedas abiertas en el período × 100. «Suspendida» es el estado del sistema que corresponde a una búsqueda "
    "congelada; cada búsqueda cuenta una sola vez."
)
LIMITACION_CANCELACION = (
    "El sistema no guarda cuándo una búsqueda pasó a Cancelada o Suspendida (no hay historial de estados de "
    "búsqueda), así que no se puede medir cuántas se cancelaron o suspendieron dentro del período ni su evolución. "
    "El valor refleja el estado actual: una búsqueda suspendida que se reactiva deja de contar."
)
MOTIVO_EMBUDO_SIN_HISTORIAL = (
    "Las postulaciones del período cambiaron de etapa sin dejar historial de movimientos, así que no se puede saber "
    "qué etapas alcanzaron. Se muestra solo dónde están hoy. Para la conversión hace falta el historial del Pipeline "
    "(recruiting_historial_pipeline), que se registra en cada movimiento."
)


def usa_manager_dashboard(usuario: Usuario) -> bool:
    """La cuenta admin@admin.com sigue en el Manager Dashboard: no ve este dashboard (el resto de los perfiles sí)."""
    return (getattr(usuario, "email", None) or "").strip().lower() == EMAIL_MANAGER_DASHBOARD


@dataclass(frozen=True)
class Periodo:
    tipo: str  # mes, trimestre o anio
    anio: int
    numero: int | None
    desde: date
    hasta: date  # inclusive

    @classmethod
    def desde_clave(cls, clave: str | None, hoy: date) -> "Periodo":
        """2026-11 (mes), 2026-T4 (trimestre) o 2026 (año); sin clave, el mes de hoy. El esquema ya validó el formato."""
        coincidencia = PATRON_PERIODO.match(clave) if clave else None
        if not coincidencia:
            return cls._mes(hoy.year, hoy.month)
        anio = int(coincidencia["anio"])
        if coincidencia["mes"]:
            return cls._mes(anio, int(coincidencia["mes"]))
        if coincidencia["trimestre"]:
            trimestre = int(coincidencia["trimestre"])
            primer_mes = (trimestre - 1) * 3 + 1
            return cls("trimestre", anio, trimestre, date(anio, primer_mes, 1), _ultimo_dia(anio, primer_mes + 2))
        return cls("anio", anio, None, date(anio, 1, 1), date(anio, 12, 31))

    @classmethod
    def _mes(cls, anio: int, mes: int) -> "Periodo":
        return cls("mes", anio, mes, date(anio, mes, 1), _ultimo_dia(anio, mes))

    @property
    def clave(self) -> str:
        if self.tipo == "mes":
            return f"{self.anio:04d}-{self.numero:02d}"
        if self.tipo == "trimestre":
            return f"{self.anio:04d}-T{self.numero}"
        return f"{self.anio:04d}"

    @property
    def etiqueta(self) -> str:
        if self.tipo == "mes":
            return f"{MESES[self.numero - 1]} de {self.anio}"
        if self.tipo == "trimestre":
            return f"{self.numero}.º trimestre de {self.anio}"
        return f"Año {self.anio}"

    @property
    def inicio(self) -> datetime:
        return datetime.combine(self.desde, time.min)

    @property
    def fin(self) -> datetime:
        """Límite exclusivo: el primer instante después del período."""
        return datetime.combine(self.hasta + timedelta(days=1), time.min)

    def meses(self, hoy: date) -> list[str]:
        """Meses del período (AAAA-MM) hasta el de hoy: los futuros no tienen datos que mostrar."""
        meses = []
        actual = self.desde
        while actual <= self.hasta and (actual.year, actual.month) <= (hoy.year, hoy.month):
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
        if usa_manager_dashboard(usuario):
            raise HTTPException(status_code=403, detail=MENSAJE_CUENTA_MANAGER)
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
            filtradas.append(func.trim(Solicitud.area) == filtros.area)
        if filtros.seniority:
            filtradas.append(func.trim(Solicitud.seniority) == filtros.seniority)

        mapa = MetricasDashboardService._mapa_etapas(db, empresa_id)
        S = MetricasDashboardService
        notas = [
            "Fechas en UTC, como el resto de Recruiting: un movimiento de las últimas horas del último día del mes "
            "(hora argentina) cae en el mes siguiente.",
            "Los candidatos que hoy están en Blacklist se cuentan: las métricas son historial.",
        ]
        if alcance.es_externo:
            notas.insert(0, "Las métricas cubren solo las búsquedas que tenés asignadas.")
        return RecruitingMetricas(
            filtros=RMFiltrosAplicados(periodo=periodo.esquema(), area=filtros.area, seniority=filtros.seniority),
            opciones=S._opciones(db, empresa_id, visibles, periodo, hoy),
            tiempo_cierre=S._tiempo_cierre(db, empresa_id, filtradas, periodo, hoy, mapa),
            embudo=S._embudo(db, empresa_id, filtradas, periodo, hoy, mapa),
            aceptacion_ofertas=RMAceptacionOfertas(
                disponible=False,
                motivo_no_disponible=MOTIVO_SIN_OFERTAS,
                dato_necesario=DATO_NECESARIO_OFERTAS,
                criterio=CRITERIO_ACEPTACION,
            ),
            cancelacion=S._cancelacion(db, filtradas, periodo),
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
        db: Session, empresa_id: uuid.UUID, filtradas: list, periodo: Periodo, hoy: date, mapa: dict[str, int]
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
                .where(*filtradas, ganada, cierres.c.cierre >= periodo.inicio, cierres.c.cierre < periodo.fin)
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
                for clave in periodo.meses(hoy)
                for c, d in [por_mes.get(clave, (0, 0))]
            ],
            criterio=CRITERIO_CIERRE,
        )

    # ---- embudo de conversión ------------------------------------------------------------------------------------

    @staticmethod
    def _embudo(
        db: Session, empresa_id: uuid.UUID, filtradas: list, periodo: Periodo, hoy: date, mapa: dict[str, int]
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
            GestionBusqueda.created_at >= periodo.inicio,
            GestionBusqueda.created_at < periodo.fin,
        ]

        def alcanzaron(orden: int):
            return func.count().filter(and_(confiable, alcanzada >= orden))

        filas = db.execute(
            select(
                mes.label("mes"),
                func.count().label("total"),
                func.count().filter(confiable).label("postulados"),
                alcanzaron(ORDEN_ENTREVISTA).label("entrevistas"),
                alcanzaron(ORDEN_OFERTA).label("ofertas"),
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
        totales = {clave: sum(getattr(f, clave) for f in filas) for clave, *_ in ETAPAS_EMBUDO}
        sin_historial = total - totales["postulados"]
        disponible = not (total and not totales["postulados"])

        etapas: list[RMEtapaEmbudo] = []
        mayor: RMMayorCaida | None = None
        if disponible:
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
            distribucion_actual=MetricasDashboardService._distribucion(distribucion) if total else [],
            evolucion=[
                RMEmbudoMes(
                    mes=clave,
                    **{c: (getattr(por_mes[clave], c) if clave in por_mes else 0) for c, *_ in ETAPAS_EMBUDO},
                )
                for clave in periodo.meses(hoy)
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
            ).where(*filtradas, Solicitud.fecha_creacion >= periodo.desde, Solicitud.fecha_creacion <= periodo.hasta)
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

    # ---- opciones de los filtros ---------------------------------------------------------------------------------

    @staticmethod
    def _opciones(db: Session, empresa_id: uuid.UUID, visibles: list, periodo: Periodo, hoy: date) -> RMOpciones:
        """Áreas y seniorities que existen en las búsquedas que ve el usuario, y los años con datos."""

        def valores(columna) -> list[str]:
            limpio = func.trim(columna)
            return list(
                db.scalars(
                    select(limpio).where(*visibles, columna.isnot(None), limpio != "").distinct().order_by(limpio)
                ).all()
            )

        areas = valores(Solicitud.area)
        # Seniorities en el orden del catálogo (Trainee, Junior...); los que no están en el catálogo, al final
        catalogo = [
            n.casefold()
            for n in db.scalars(select(RecruitingNivelSeniority.nombre).order_by(RecruitingNivelSeniority.id))
        ]
        seniorities = sorted(
            valores(Solicitud.seniority),
            key=lambda s: (catalogo.index(s.casefold()) if s.casefold() in catalogo else len(catalogo), s.casefold()),
        )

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
        anios_con_datos = [f.year for f in (primera_busqueda, primera_postulacion) if f is not None]
        desde = max(ANIO_MINIMO_PERIODO, min(anios_con_datos, default=hoy.year))
        hasta = max(hoy.year, periodo.anio)
        anios = sorted(set(range(desde, hasta + 1)) | {periodo.anio})
        return RMOpciones(areas=areas, seniorities=seniorities, anios=anios)
