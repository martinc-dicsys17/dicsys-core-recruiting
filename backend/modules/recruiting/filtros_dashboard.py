"""Filtros comunes de los dashboards de Recruiting: período (mes, trimestre o año), área y seniority, y la agrupación
temporal de las evoluciones. Los usan las métricas del Dashboard (metricas_dashboard.py) y el análisis de usuarios
externos (manager_dashboard.py), así los dos interpretan igual el mismo filtro.

Área: la búsqueda la guarda como texto libre (sin clave foránea a los departamentos de Nómina), así que se compara por una
clave que ignora espacios de más, mayúsculas y tildes y nada más: «Operaciones / IT» y «Operaciones» son áreas distintas,
no se unen por parecidos.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, literal

from backend.modules.recruiting.models import Solicitud
from backend.modules.recruiting.schemas import PATRON_PERIODO, RMPeriodo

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


AGRUPACIONES = ("mes", "trimestre", "anio")


def clave_agrupada(mes: str, agrupacion: str) -> str:
    """La agrupación a la que pertenece un mes (AAAA-MM): el mismo mes, su trimestre (AAAA-T1 a AAAA-T4) o su año (AAAA)."""
    anio, numero = mes.split("-")
    if agrupacion == "trimestre":
        return f"{anio}-T{(int(numero) - 1) // 3 + 1}"
    if agrupacion == "anio":
        return anio
    return mes


def agrupar_meses(meses: list[str], agrupacion: str) -> list[str]:
    """Las agrupaciones que cubren esos meses, sin repetir y en orden."""
    vistas: list[str] = []
    for mes in meses:
        clave = clave_agrupada(mes, agrupacion)
        if clave not in vistas:
            vistas.append(clave)
    return vistas


def texto_area(columna):
    """El área sin espacios de más (al principio, al final ni repetidos en el medio)."""
    return func.regexp_replace(func.trim(columna), r"\s+", " ", "g")


def clave_area(columna):
    """Clave para comparar áreas: la búsqueda guarda el área como texto libre (sin clave foránea a los departamentos),
    así que «Administración», « administracion » y «ADMINISTRACION» son la misma. Ignora espacios, mayúsculas y
    tildes."""
    return func.translate(func.lower(texto_area(columna)), "áéíóúü", "aeiouu")


def clave_area_texto(texto: str) -> str:
    """La misma clave que clave_area, para un texto en Python (las opciones del combo)."""
    return " ".join(texto.split()).lower().translate(str.maketrans("áéíóúü", "aeiouu"))


# Niveles que el formulario de búsquedas guarda con otro nombre que el catálogo (recruiting_niveles_seniority): son el
# mismo nivel y el filtro tiene que juntarlos («Semi Sr» lo escribe el formulario; «Semi Senior» es del catálogo).
EQUIVALENCIAS_SENIORITY = (("semi senior", "semi sr"),)


def variantes_seniority(seniority: str) -> list[str]:
    """El nivel pedido y sus otras escrituras, en minúsculas y sin espacios de más."""
    clave = " ".join(seniority.split()).lower()
    for grupo in EQUIVALENCIAS_SENIORITY:
        if clave in grupo:
            return list(grupo)
    return [clave]


def condiciones_busqueda(area: str | None, seniority: str | None) -> list:
    """Condiciones sobre Solicitud de los filtros de área y seniority (los dos son texto en la búsqueda)."""
    condiciones = []
    if area:
        condiciones.append(clave_area(Solicitud.area) == clave_area(literal(area)))
    if seniority:
        # La búsqueda guarda el nombre del nivel del catálogo (recruiting_niveles_seniority), sin clave foránea
        condiciones.append(func.lower(func.trim(Solicitud.seniority)).in_(variantes_seniority(seniority)))
    return condiciones
