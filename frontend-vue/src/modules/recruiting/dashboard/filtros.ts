import type { FiltrosDashboard, TipoPeriodo, Vista } from './types'

/**
 * Reglas puras del Dashboard de Recruiting: filtros ↔ URL (para compartir una consulta), opciones de período y
 * formatos para mostrar. Sin dependencias del navegador, para probarlas con `node --test`.
 *
 * En la URL: `periodo` (2026-11, 2026-T4 o 2026, el mismo formato que la API), `area`, `seniority` y `vista`
 * (`gerencial`; sin ella, la operativa).
 */

type Query = Record<string, unknown>

export const MESES = [
  'Enero',
  'Febrero',
  'Marzo',
  'Abril',
  'Mayo',
  'Junio',
  'Julio',
  'Agosto',
  'Septiembre',
  'Octubre',
  'Noviembre',
  'Diciembre',
] as const

export const TIPOS_PERIODO: { valor: TipoPeriodo; etiqueta: string }[] = [
  { valor: 'mes', etiqueta: 'Mes' },
  { valor: 'trimestre', etiqueta: 'Trimestre' },
  { valor: 'anio', etiqueta: 'Año' },
]

const ANIO_MINIMO = 2000
const ANIO_MAXIMO = 2100
const PATRON_PERIODO = /^(\d{4})(?:-(\d{2})|-T([1-4]))?$/

function texto(valor: unknown): string {
  const primero = Array.isArray(valor) ? valor[0] : valor
  return typeof primero === 'string' ? primero.replace(/\s+/g, ' ').trim() : ''
}

const trimestreDe = (mes: number) => Math.floor((mes - 1) / 3) + 1

/** El mes actual: el período con el que abre el dashboard. */
export function filtrosPorDefecto(hoy: Date): FiltrosDashboard {
  return { tipo: 'mes', anio: hoy.getFullYear(), numero: hoy.getMonth() + 1, area: '', seniority: '' }
}

/** Lee `periodo` de la URL; uno ausente o mal formado vuelve al mes actual. */
export function periodoDesdeTexto(valor: string, hoy: Date): Pick<FiltrosDashboard, 'tipo' | 'anio' | 'numero'> {
  const coincidencia = PATRON_PERIODO.exec(valor.toUpperCase())
  const anio = coincidencia ? Number(coincidencia[1]) : 0
  if (!coincidencia || anio < ANIO_MINIMO || anio > ANIO_MAXIMO) {
    const { tipo, anio: actual, numero } = filtrosPorDefecto(hoy)
    return { tipo, anio: actual, numero }
  }
  if (coincidencia[2]) {
    const mes = Number(coincidencia[2])
    return mes >= 1 && mes <= 12 ? { tipo: 'mes', anio, numero: mes } : periodoDesdeTexto('', hoy)
  }
  if (coincidencia[3]) return { tipo: 'trimestre', anio, numero: Number(coincidencia[3]) }
  return { tipo: 'anio', anio, numero: null }
}

export function filtrosDesdeQuery(query: Query, hoy: Date): FiltrosDashboard {
  return {
    ...periodoDesdeTexto(texto(query.periodo), hoy),
    area: texto(query.area),
    seniority: texto(query.seniority),
  }
}

export function vistaDesdeQuery(query: Query): Vista {
  return texto(query.vista) === 'gerencial' ? 'gerencial' : 'operativa'
}

/** Clave del período en el formato de la API y de la URL: 2026-11, 2026-T4 o 2026. */
export function claveDePeriodo(f: Pick<FiltrosDashboard, 'tipo' | 'anio' | 'numero'>): string {
  const anio = String(f.anio).padStart(4, '0')
  if (f.tipo === 'mes') return `${anio}-${String(f.numero ?? 1).padStart(2, '0')}`
  if (f.tipo === 'trimestre') return `${anio}-T${f.numero ?? 1}`
  return anio
}

/** Query de la URL: el período siempre (así el enlace muestra lo mismo otro día) y el resto solo si se eligió. */
export function queryDesdeFiltros(f: FiltrosDashboard, vista: Vista): Record<string, string> {
  const query: Record<string, string> = { periodo: claveDePeriodo(f) }
  if (f.area) query.area = f.area
  if (f.seniority) query.seniority = f.seniority
  if (vista === 'gerencial') query.vista = 'gerencial'
  return query
}

/** Parámetros de la API (`vista` es solo de la pantalla). */
export function parametrosApi(f: FiltrosDashboard): string {
  return new URLSearchParams(queryDesdeFiltros(f, 'operativa')).toString()
}

/**
 * Al cambiar el tipo de período se conserva el año: en el año en curso se elige el mes o trimestre actual; en uno
 * pasado, el último (el que tiene el período completo).
 */
export function cambiarTipo(f: FiltrosDashboard, tipo: TipoPeriodo, hoy: Date): FiltrosDashboard {
  const enCurso = f.anio === hoy.getFullYear()
  const numero =
    tipo === 'mes' ? (enCurso ? hoy.getMonth() + 1 : 12) : tipo === 'trimestre' ? (enCurso ? trimestreDe(hoy.getMonth() + 1) : 4) : null
  return { ...f, tipo, numero }
}

/** Al cambiar el año, un mes o trimestre que en ese año todavía no llegó pasa al actual. */
export function cambiarAnio(f: FiltrosDashboard, anio: number, hoy: Date): FiltrosDashboard {
  const maximo = maximoNumero(f.tipo, anio, hoy)
  return { ...f, anio, numero: f.numero === null ? null : Math.min(f.numero, maximo ?? f.numero) }
}

function maximoNumero(tipo: TipoPeriodo, anio: number, hoy: Date): number | null {
  if (tipo === 'anio') return null
  const total = tipo === 'mes' ? 12 : 4
  if (anio !== hoy.getFullYear()) return total
  return tipo === 'mes' ? hoy.getMonth() + 1 : trimestreDe(hoy.getMonth() + 1)
}

/**
 * Meses o trimestres que se pueden elegir en ese año (en el año en curso, hasta el actual). Incluye siempre el elegido:
 * un enlace compartido con un mes que todavía no llegó se ve igual en el combo.
 */
export function opcionesNumero(
  tipo: TipoPeriodo,
  anio: number,
  hoy: Date,
  elegido: number | null = null,
): { valor: number; etiqueta: string }[] {
  const maximo = Math.max(maximoNumero(tipo, anio, hoy) ?? 0, tipo === 'anio' ? 0 : (elegido ?? 0))
  return Array.from({ length: maximo }, (_, i) => ({
    valor: i + 1,
    etiqueta: tipo === 'mes' ? MESES[i]! : `${i + 1}.º trimestre`,
  }))
}

/** Años para elegir: los que tienen datos, el actual y el elegido, del más reciente al más antiguo. */
export function opcionesAnio(conDatos: number[], elegido: number, hoy: Date): number[] {
  return [...new Set([...conDatos, elegido, hoy.getFullYear()])].sort((a, b) => b - a)
}

export function hayFiltrosElegidos(f: FiltrosDashboard, hoy: Date): boolean {
  return claveDePeriodo(f) !== claveDePeriodo(filtrosPorDefecto(hoy)) || Boolean(f.area || f.seniority)
}

// ---- formatos ----------------------------------------------------------------------------------------------------

const DECIMAL = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 1 })
const ENTERO = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 0 })

export const SIN_DATOS = 'Sin datos'

export function formatoNumero(valor: number): string {
  return Number.isInteger(valor) ? ENTERO.format(valor) : DECIMAL.format(valor)
}

/** 30,5 % ; null es «Sin datos» (no hay base para el porcentaje), que no es lo mismo que 0 %. */
export function formatoPorcentaje(valor: number | null): string {
  return valor === null ? SIN_DATOS : `${DECIMAL.format(valor)} %`
}

export function formatoDias(valor: number | null): string {
  if (valor === null) return SIN_DATOS
  return `${DECIMAL.format(valor)} ${valor === 1 ? 'día' : 'días'}`
}

export function plural(cantidad: number, singular: string, varios: string): string {
  return `${formatoNumero(cantidad)} ${cantidad === 1 ? singular : varios}`
}

/** «Nov» para el eje (todos los meses del período son del mismo año) y «Noviembre de 2026» para el detalle. */
export function etiquetaMes(mes: string, larga = false): string {
  const [anio, numero] = mes.split('-')
  const nombre = MESES[Number(numero) - 1] ?? mes
  return larga ? `${nombre} de ${anio}` : nombre.slice(0, 3)
}

/** Lo que se está mirando, en una línea: «Noviembre de 2026 · Todas las áreas · Todos los seniorities». */
export function resumenFiltros(etiquetaPeriodo: string, area: string | null, seniority: string | null): string {
  return [etiquetaPeriodo, area || 'Todas las áreas', seniority ? `Seniority ${seniority}` : 'Todos los seniorities'].join(
    ' · ',
  )
}
