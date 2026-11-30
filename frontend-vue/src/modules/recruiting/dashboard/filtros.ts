import type { Agrupacion, FiltrosDashboard } from './types'

/**
 * Reglas puras del Dashboard de Recruiting: filtros ↔ URL (para compartir una consulta), opciones de período y
 * formatos para mostrar. Sin dependencias del navegador, para probarlas con `node --test`.
 *
 * En la URL: `periodo` (el mismo formato que la API: 2026-11 un mes, 2026-T4 un trimestre, 2026 todos los meses del
 * año, y con `todos` en lugar del año, todos los años: todos-11, todos-T4 o todos, el historial completo), `area` y
 * `seniority`.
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

export const TODOS_LOS_MESES = 'Todos los meses'
export const TODOS_LOS_ANIOS = 'Todos los años'

const ANIO_MINIMO = 2000
const ANIO_MAXIMO = 2100
const PATRON_PERIODO = /^(\d{4}|TODOS)(?:-(\d{2})|-T([1-4]))?$/

function texto(valor: unknown): string {
  const primero = Array.isArray(valor) ? valor[0] : valor
  return typeof primero === 'string' ? primero.replace(/\s+/g, ' ').trim() : ''
}

/** El mes actual: el período con el que abre el dashboard. */
export function filtrosPorDefecto(hoy: Date): FiltrosDashboard {
  return { mes: hoy.getMonth() + 1, trimestre: null, anio: hoy.getFullYear(), area: '', seniority: '', agrupacion: 'mes' }
}

/** Lee `periodo` de la URL; uno ausente o mal formado vuelve al mes actual. */
type Periodo = Pick<FiltrosDashboard, 'mes' | 'trimestre' | 'anio'>

export function periodoDesdeTexto(valor: string, hoy: Date): Periodo {
  const coincidencia = PATRON_PERIODO.exec(valor.toUpperCase())
  const anio = coincidencia && coincidencia[1] !== 'TODOS' ? Number(coincidencia[1]) : null
  const mes = coincidencia?.[2] ? Number(coincidencia[2]) : null
  const trimestre = coincidencia?.[3] ? Number(coincidencia[3]) : null
  if (!coincidencia || (anio !== null && (anio < ANIO_MINIMO || anio > ANIO_MAXIMO)) || (mes !== null && (mes < 1 || mes > 12))) {
    const { mes: actual, anio: esteAnio } = filtrosPorDefecto(hoy)
    return { mes: actual, trimestre: null, anio: esteAnio }
  }
  return { mes, trimestre, anio }
}

export function filtrosDesdeQuery(query: Query, hoy: Date): FiltrosDashboard {
  return {
    ...periodoDesdeTexto(texto(query.periodo), hoy),
    area: texto(query.area),
    seniority: texto(query.seniority),
    agrupacion: agrupacionDesdeTexto(texto(query.agrupacion)),
  }
}

const AGRUPACIONES: Agrupacion[] = ['mes', 'trimestre', 'anio']

/** La agrupación de la URL; una ausente o desconocida es por mes. */
export function agrupacionDesdeTexto(valor: string): Agrupacion {
  return AGRUPACIONES.find((a) => a === valor.toLowerCase()) ?? 'mes'
}

/** Opciones del selector de agrupación de las evoluciones. */
export const OPCIONES_AGRUPACION: { valor: Agrupacion; etiqueta: string }[] = [
  { valor: 'mes', etiqueta: 'Mensual' },
  { valor: 'trimestre', etiqueta: 'Trimestral' },
  { valor: 'anio', etiqueta: 'Anual' },
]

/** Con un solo mes elegido (mes + año) no hay evolución que agrupar: el selector no se muestra. */
export const permiteAgrupar = (f: Pick<FiltrosDashboard, 'mes' | 'anio'>): boolean => !(f.mes !== null && f.anio !== null)

/** Nombre de la unidad de la agrupación, para los títulos: «mes», «trimestre» o «año». */
export const unidadAgrupacion = (a: Agrupacion): string => ({ mes: 'mes', trimestre: 'trimestre', anio: 'año' })[a]

/** Clave del período en el formato de la API y de la URL: 2026-11, 2026-T4, 2026, todos-11, todos-T4 o todos. */
export function claveDePeriodo(f: Periodo): string {
  const anio = f.anio === null ? 'todos' : String(f.anio).padStart(4, '0')
  if (f.mes !== null) return `${anio}-${String(f.mes).padStart(2, '0')}`
  return f.trimestre !== null ? `${anio}-T${f.trimestre}` : anio
}

/** Query de la URL: el período siempre (así el enlace muestra lo mismo otro día) y el resto solo si se eligió. */
export function queryDesdeFiltros(f: FiltrosDashboard): Record<string, string> {
  const query: Record<string, string> = { periodo: claveDePeriodo(f) }
  if (f.area) query.area = f.area
  if (f.seniority) query.seniority = f.seniority
  if (f.agrupacion !== 'mes') query.agrupacion = f.agrupacion
  return query
}

/** Parámetros de la API: los mismos que la URL. */
export function parametrosApi(f: FiltrosDashboard): string {
  return new URLSearchParams(queryDesdeFiltros(f)).toString()
}

/** Valor del combo «Mes o trimestre»: null (todos los meses), M1 a M12 o T1 a T4. */
export type ValorParte = string | null

export function valorParte(f: Pick<FiltrosDashboard, 'mes' | 'trimestre'>): ValorParte {
  if (f.mes !== null) return `M${f.mes}`
  return f.trimestre !== null ? `T${f.trimestre}` : null
}

export function parteDesdeValor(valor: ValorParte): Pick<FiltrosDashboard, 'mes' | 'trimestre'> {
  const numero = Number(valor?.slice(1))
  if (valor?.startsWith('M')) return { mes: numero, trimestre: null }
  if (valor?.startsWith('T')) return { mes: null, trimestre: numero }
  return { mes: null, trimestre: null }
}

const MESES_TRIMESTRE = ['Ene a Mar', 'Abr a Jun', 'Jul a Sep', 'Oct a Dic'] as const

/**
 * Opciones del combo, en grupos: «Todos los meses», los 12 meses del calendario siempre (tengan o no datos) y los
 * cuatro trimestres. Se combinan con el combo de año (un año o todos).
 */
export function opcionesParte(): { grupo: string; opciones: { valor: ValorParte; etiqueta: string }[] }[] {
  return [
    { grupo: 'Período completo', opciones: [{ valor: null, etiqueta: TODOS_LOS_MESES }] },
    { grupo: 'Meses', opciones: MESES.map((nombre, i) => ({ valor: `M${i + 1}`, etiqueta: nombre })) },
    {
      grupo: 'Trimestres',
      opciones: MESES_TRIMESTRE.map((meses, i) => ({ valor: `T${i + 1}`, etiqueta: `T${i + 1} (${meses})` })),
    },
  ]
}

/**
 * Años para elegir: los que tienen datos (el backend manda del primero al actual), el actual y el elegido, del más
 * reciente al más antiguo, después de «Todos los años» (null).
 */
export function opcionesAnio(conDatos: number[], elegido: number | null, hoy: Date): { valor: number | null; etiqueta: string }[] {
  const anios = [...new Set([...conDatos, hoy.getFullYear(), ...(elegido === null ? [] : [elegido])])].sort((a, b) => b - a)
  return [{ valor: null, etiqueta: TODOS_LOS_ANIOS }, ...anios.map((a) => ({ valor: a, etiqueta: String(a) }))]
}

const SIN_TILDE: Record<string, string> = { á: 'a', é: 'e', í: 'i', ó: 'o', ú: 'u', ü: 'u' }

/** Clave de un área, como la compara el backend: sin espacios de más, mayúsculas ni tildes (es texto libre). */
export function claveArea(area: string): string {
  return area
    .replace(/\s+/g, ' ')
    .trim()
    .toLowerCase()
    .replace(/[áéíóúü]/g, (letra) => SIN_TILDE[letra] ?? letra)
}

/**
 * Opciones del combo de área: «Todas las áreas» primero y las del backend. La elegida (de un enlace compartido) se
 * agrega solo si no coincide con ninguna, para no repetir un área escrita distinto. `valor` es la opción que la
 * representa en el combo.
 */
export function opcionesArea(areas: string[], elegida: string): { opciones: { valor: string; etiqueta: string }[]; valor: string } {
  const existente = elegida ? areas.find((a) => claveArea(a) === claveArea(elegida)) : undefined
  const lista = elegida && !existente ? [elegida, ...areas] : areas
  return {
    opciones: [{ valor: '', etiqueta: 'Todas las áreas' }, ...lista.map((a) => ({ valor: a, etiqueta: a }))],
    valor: existente ?? elegida,
  }
}

export function hayFiltrosElegidos(f: FiltrosDashboard, hoy: Date): boolean {
  return claveDePeriodo(f) !== claveDePeriodo(filtrosPorDefecto(hoy)) || Boolean(f.area || f.seniority) || f.agrupacion !== 'mes'
}

// ---- formatos ----------------------------------------------------------------------------------------------------

const DECIMAL = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 1 })
const UN_DECIMAL = new Intl.NumberFormat('es-AR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const ENTERO = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 0 })

export const SIN_DATOS = 'Sin datos'

export function formatoNumero(valor: number): string {
  return Number.isInteger(valor) ? ENTERO.format(valor) : DECIMAL.format(valor)
}

/** 30,5 % (siempre un decimal); null es «Sin datos» (no hay base para el porcentaje), que no es lo mismo que 0,0 %. */
export function formatoPorcentaje(valor: number | null): string {
  return valor === null ? SIN_DATOS : `${UN_DECIMAL.format(valor)} %`
}

/** Días enteros (el promedio se redondea para mostrar). */
export function formatoDias(valor: number | null): string {
  if (valor === null) return SIN_DATOS
  const dias = Math.round(valor)
  return `${ENTERO.format(dias)} ${dias === 1 ? 'día' : 'días'}`
}

export function plural(cantidad: number, singular: string, varios: string): string {
  return `${formatoNumero(cantidad)} ${cantidad === 1 ? singular : varios}`
}

/**
 * «Nov» para el eje (todos los meses del período son del mismo año) y «Noviembre de 2026» para el detalle. Con la
 * agrupación trimestral (2026-T4) o anual (2026) la etiqueta es «T4» / «4.º trimestre de 2026» o el año.
 */
export function etiquetaMes(mes: string, larga = false): string {
  const trimestre = /^(\d{4})-T([1-4])$/.exec(mes)
  if (trimestre) return larga ? `${trimestre[2]}.º trimestre de ${trimestre[1]}` : `T${trimestre[2]}`
  if (/^\d{4}$/.test(mes)) return mes
  const [anio, numero] = mes.split('-')
  const nombre = MESES[Number(numero) - 1] ?? mes
  return larga ? `${nombre} de ${anio}` : nombre.slice(0, 3)
}

/**
 * Etiquetas del eje de un gráfico mensual. Un solo año: «Nov». Varios años (todos los años): «Nov 2025»; si son más
 * de 12 meses, solo se rotula el primero y cada enero («Ene 2026»), para que entren.
 */
export function etiquetasEje(meses: string[]): string[] {
  // Trimestres (2026-T4) o años (2026): «T4 2026» si abarcan varios años, «T4» o «2026» si no
  if (meses.length && meses.every((m) => /^\d{4}(-T[1-4])?$/.test(m))) {
    const varios = new Set(meses.map((m) => m.slice(0, 4))).size > 1
    return meses.map((m) => (m.length === 4 ? m : varios ? `${etiquetaMes(m)} ${m.slice(0, 4)}` : etiquetaMes(m)))
  }
  const variosAnios = new Set(meses.map((m) => m.slice(0, 4))).size > 1
  if (!variosAnios) return meses.map((m) => etiquetaMes(m))
  return meses.map((m, i) =>
    meses.length <= 12 || i === 0 || m.endsWith('-01') ? `${etiquetaMes(m)} ${m.slice(0, 4)}` : '',
  )
}

/** Lo que se está mirando, en una línea: «Noviembre de 2026 · Todas las áreas · Todos los seniorities». */
export function resumenFiltros(etiquetaPeriodo: string, area: string | null, seniority: string | null): string {
  return [etiquetaPeriodo, area || 'Todas las áreas', seniority ? `Seniority ${seniority}` : 'Todos los seniorities'].join(
    ' · ',
  )
}
