import { etiquetaMes, formatoDias, formatoNumero, formatoPorcentaje, plural } from './filtros.ts'
import { COLOR } from './paleta.ts'
import type { Embudo, EtapaEmbudo, Gerencial, MetricasDashboard, PuntoMensual, SerieLinea } from './types'

/**
 * Textos y medidas de los gráficos del Dashboard (puros, sin Vue). Todo sale de la respuesta del backend: acá no se
 * recalcula ninguna métrica, solo se presenta.
 */

/**
 * Color de cada etapa del embudo, el mismo en todos los gráficos (paleta.ts): Postulados azul, Entrevistas celeste,
 * Ofertas violeta e Ingresos verde. Validado para daltonismo en este orden.
 */
export const COLOR_ETAPA = {
  postulados: COLOR.marca,
  entrevistas: COLOR.celeste,
  ofertas: COLOR.violeta,
  ingresos: COLOR.verde,
} as const
/** Serie única por defecto de los gráficos mensuales (azul de marca). */
export const COLOR_SERIE = COLOR.marca

/** Ancho de una barra en % del máximo; una cantidad positiva nunca queda invisible. */
export function anchoBarra(cantidad: number, maximo: number): number {
  if (maximo <= 0 || cantidad <= 0) return 0
  return Math.max(1.5, Math.round((cantidad / maximo) * 1000) / 10)
}

/** «75 % avanza · se pierden 3 (25 %)» entre una etapa y la anterior; null para la primera. */
export function textoTransicion(etapa: EtapaEmbudo): string | null {
  if (etapa.clave === 'postulados') return null
  if (etapa.conversion_desde_anterior === null) return 'Sin datos: la etapa anterior no tiene postulaciones'
  // Más postulaciones que en la etapa anterior (datos históricos incompletos): no hay pérdida que mostrar
  if (etapa.perdidas_desde_anterior === null) return `${formatoPorcentaje(etapa.conversion_desde_anterior)} · más que en la etapa anterior (ver aviso)`
  const perdidas = etapa.perdidas_desde_anterior
  const perdida = perdidas === 1 ? 'se pierde 1' : `se pierden ${formatoNumero(perdidas)}`
  return `${formatoPorcentaje(etapa.conversion_desde_anterior)} avanza · ${perdida} (${formatoPorcentaje(etapa.perdida_desde_anterior)})`
}

export function mensajeMayorCaida(embudo: Embudo): string | null {
  const caida = embudo.mayor_caida
  if (!caida) return null
  return `La mayor pérdida está entre ${caida.desde} y ${caida.hasta}: se pierde el ${formatoPorcentaje(caida.perdida_porcentaje)} (${plural(caida.perdidas, 'postulación', 'postulaciones')}).`
}

export function esMayorCaida(embudo: Embudo, etapa: EtapaEmbudo): boolean {
  return embudo.mayor_caida?.hasta === etapa.nombre
}

/** Puntos del gráfico «Tiempo promedio de cierre por mes». */
export function puntosCierre(datos: MetricasDashboard): PuntoMensual[] {
  return datos.tiempo_cierre.evolucion.map((m) => ({
    mes: m.mes,
    valor: m.promedio_dias,
    detalle: [
      `${etiquetaMes(m.mes, true)}: ${formatoDias(m.promedio_dias)}`,
      plural(m.busquedas_cerradas, 'búsqueda cerrada', 'búsquedas cerradas'),
    ],
  }))
}

/** Puntos del gráfico «Postulaciones por mes»: la cantidad y hasta dónde llegaron. */
export function puntosPostulaciones(datos: MetricasDashboard): PuntoMensual[] {
  return datos.embudo.evolucion.map((m) => ({
    mes: m.mes,
    valor: m.postulados,
    detalle: [
      `${etiquetaMes(m.mes, true)}: ${plural(m.postulados, 'postulación', 'postulaciones')}`,
      `${formatoNumero(m.entrevistas)} a entrevistas · ${formatoNumero(m.ofertas)} a ofertas · ${formatoNumero(m.ingresos)} a ingreso`,
    ],
  }))
}

/** Detalle bajo el tiempo de cierre: base del promedio y lo que quedó afuera. */
export function notasCierre(datos: MetricasDashboard): string[] {
  const c = datos.tiempo_cierre
  const notas: string[] = []
  if (c.ganadas_sin_registro_de_cierre)
    notas.push(
      `${plural(c.ganadas_sin_registro_de_cierre, 'búsqueda Ganada no tiene', 'búsquedas Ganadas no tienen')} un pase a Ingreso registrado: sin fecha de cierre, no se promedian (no dependen del período).`,
    )
  if (c.cierres_inconsistentes)
    notas.push(
      `${plural(c.cierres_inconsistentes, 'cierre del período quedó', 'cierres del período quedaron')} afuera por tener fecha anterior a la apertura.`,
    )
  return notas
}

/** «3 aceptadas de 5 enviadas · 1 pendiente · 1 rechazada»; sin ofertas, el motivo («No hay ofertas…»). */
export function detalleOfertas(datos: MetricasDashboard): string | undefined {
  const o = datos.aceptacion_ofertas
  if (!o.ofertas_realizadas) return o.motivo_no_disponible ?? undefined
  const aceptadas = o.ofertas_aceptadas ?? 0
  const pendientes = o.ofertas_pendientes ?? 0
  const rechazadas = o.ofertas_rechazadas ?? 0
  return `${plural(aceptadas, 'aceptada', 'aceptadas')} de ${plural(o.ofertas_realizadas, 'enviada', 'enviadas')} · ${plural(pendientes, 'pendiente', 'pendientes')} · ${plural(rechazadas, 'rechazada', 'rechazadas')}`
}

/** «12 de 40 búsquedas abiertas en el período: 9 canceladas y 3 suspendidas». */
export function detalleCancelacion(datos: MetricasDashboard): string {
  const c = datos.cancelacion
  if (!c.busquedas_abiertas) return 'No se abrieron búsquedas en el período'
  return `${formatoNumero(c.canceladas + c.suspendidas)} de ${plural(c.busquedas_abiertas, 'búsqueda abierta', 'búsquedas abiertas')} en el período: ${formatoNumero(c.canceladas)} ${c.canceladas === 1 ? 'cancelada' : 'canceladas'} y ${formatoNumero(c.suspendidas)} ${c.suspendidas === 1 ? 'suspendida' : 'suspendidas'}`
}

export function detalleCierre(datos: MetricasDashboard): string {
  const n = datos.tiempo_cierre.busquedas_cerradas
  return n ? `Promedio de ${plural(n, 'búsqueda cerrada', 'búsquedas cerradas')} en el período` : 'Ninguna búsqueda se cerró en el período'
}

/** Postulaciones del período y cuántas llegaron a Ingreso (la punta del embudo). */
export function detallePostulaciones(datos: MetricasDashboard): string {
  const embudo = datos.embudo
  const ingresos = embudo.etapas.find((e) => e.clave === 'ingresos')
  if (!embudo.postulaciones) return 'No hubo postulaciones en el período'
  if (!embudo.conversion_disponible || !ingresos) return 'Conversión no disponible: falta el historial de movimientos'
  return `${plural(ingresos.cantidad, 'llegó', 'llegaron')} a Ingreso (${formatoPorcentaje(ingresos.porcentaje_del_inicio)})`
}

// ---- secciones del rol Administrador (Manager Dashboard) ------------------------------------------------------------------------

/** Abiertas azul, Cerradas verde (como Ingresos) y Canceladas naranja (el color de las alertas). */
export const COLORES_VOLUMEN = {
  abiertas: COLOR.marca,
  cerradas: COLOR.verde,
  canceladas: COLOR.naranjaOscuro,
  suspendidas: COLOR.naranja,
} as const
/** Cada tasa de paso lleva el color de la etapa a la que se llega. */
export const COLORES_CONVERSION = [COLOR.celeste, COLOR.violeta, COLOR.verde] as const

/** Porcentaje con un decimal; null si no hay base (no es 0). */
function tasa(parte: number, total: number): number | null {
  return total > 0 ? Math.round((parte * 1000) / total) / 10 : null
}

/** Puntos del gráfico «Ingresos concretados por mes». */
export function puntosIngresos(g: Gerencial): PuntoMensual[] {
  return g.ingresos.map((m) => ({
    mes: m.mes,
    valor: m.ingresos,
    detalle: [`${etiquetaMes(m.mes, true)}: ${plural(m.ingresos, 'ingreso', 'ingresos')}`],
  }))
}

/** Series del gráfico agrupado «Volumen de búsquedas». */
export function seriesVolumen(g: Gerencial): { meses: string[]; series: { nombre: string; color: string; valores: number[] }[] } {
  return {
    meses: g.volumen.map((v) => v.mes),
    series: [
      { nombre: 'Abiertas', color: COLORES_VOLUMEN.abiertas, valores: g.volumen.map((v) => v.abiertas) },
      { nombre: 'Cerradas', color: COLORES_VOLUMEN.cerradas, valores: g.volumen.map((v) => v.cerradas) },
      { nombre: 'Canceladas (mes de apertura)', color: COLORES_VOLUMEN.canceladas, valores: g.volumen.map((v) => v.canceladas) },
      { nombre: 'Suspendidas (mes de apertura)', color: COLORES_VOLUMEN.suspendidas, valores: g.volumen.map((v) => v.suspendidas) },
    ],
  }
}

/** Línea del tiempo promedio de cierre por mes (días; un mes sin cierres es «Sin datos»). */
export function serieCierre(datos: MetricasDashboard): { meses: string[]; series: SerieLinea[] } {
  const evolucion = datos.tiempo_cierre.evolucion
  return {
    meses: evolucion.map((m) => m.mes),
    series: [{ nombre: 'Promedio de días', color: COLOR.violeta, valores: evolucion.map((m) => m.promedio_dias) }],
  }
}

/**
 * Tasas de conversión del embudo por mes de postulación: Postulados → Entrevistas, Entrevistas → Ofertas y
 * Ofertas → Ingresos (en %). Sin postulaciones en la etapa anterior, el mes es «Sin datos».
 */
export function seriesConversion(datos: MetricasDashboard): { meses: string[]; series: SerieLinea[] } {
  const evolucion = datos.embudo.evolucion
  return {
    meses: evolucion.map((m) => m.mes),
    series: [
      { nombre: 'Postulados → Entrevistas', color: COLORES_CONVERSION[0], valores: evolucion.map((m) => tasa(m.entrevistas, m.postulados)) },
      { nombre: 'Entrevistas → Ofertas', color: COLORES_CONVERSION[1], valores: evolucion.map((m) => tasa(m.ofertas, m.entrevistas)) },
      { nombre: 'Ofertas → Ingresos', color: COLORES_CONVERSION[2], valores: evolucion.map((m) => tasa(m.ingresos, m.ofertas)) },
    ],
  }
}

/**
 * Postulaciones por mes de postulación y hasta qué etapa llegaron (una serie por etapa, con el color de la etapa). Son
 * los mismos números del embudo por mes, que el backend ya manda.
 */
export function seriesPostulacionesPorEtapa(datos: MetricasDashboard): {
  meses: string[]
  series: { nombre: string; color: string; valores: number[] }[]
} {
  const evolucion = datos.embudo.evolucion
  return {
    meses: evolucion.map((m) => m.mes),
    series: [
      { nombre: 'Postulados', color: COLOR_ETAPA.postulados, valores: evolucion.map((m) => m.postulados) },
      { nombre: 'Entrevistas', color: COLOR_ETAPA.entrevistas, valores: evolucion.map((m) => m.entrevistas) },
      { nombre: 'Ofertas', color: COLOR_ETAPA.ofertas, valores: evolucion.map((m) => m.ofertas) },
      { nombre: 'Ingresos', color: COLOR_ETAPA.ingresos, valores: evolucion.map((m) => m.ingresos) },
    ],
  }
}

/** Ingresos concretados en el período: la suma de los ingresos por mes que manda el backend. */
export function totalIngresos(g: Gerencial): number {
  return g.ingresos.reduce((total, m) => total + m.ingresos, 0)
}

/** Línea de contexto de la tarjeta de ingresos del Manager: en cuántos meses hubo ingresos, o que no hubo. */
export function detalleIngresos(g: Gerencial): string {
  const meses = g.ingresos.filter((m) => m.ingresos > 0).length
  if (!meses) return 'Nadie pasó a Ingreso en el período'
  return g.ingresos.length > 1 ? `En ${plural(meses, 'mes', 'meses')} del período` : 'Personas que pasaron a Ingreso'
}

/** Búsquedas cerradas con éxito (Ganadas) en el período: la suma de las cerradas por mes del volumen. */
export function totalCerradas(g: Gerencial): number {
  return g.volumen.reduce((total, m) => total + m.cerradas, 0)
}
