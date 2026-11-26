import { etiquetaMes, formatoDias, formatoNumero, formatoPorcentaje, plural } from './filtros.ts'
import type { Embudo, EtapaEmbudo, MetricasDashboard, PuntoMensual } from './types'

/**
 * Textos y medidas de los gráficos del Dashboard (puros, sin Vue). Todo sale de la respuesta del backend: acá no se
 * recalcula ninguna métrica, solo se presenta.
 */

/** Gama ordinal de las etapas del embudo (primary 300 → 900, validada: una tinta, luminosidad monótona). */
export const COLORES_EMBUDO = ['#47a3f3', '#0967d2', '#03449e', '#002159'] as const
/** Serie única de los gráficos mensuales (primary 500). */
export const COLOR_SERIE = '#0967d2'

/** Ancho de una barra en % del máximo; una cantidad positiva nunca queda invisible. */
export function anchoBarra(cantidad: number, maximo: number): number {
  if (maximo <= 0 || cantidad <= 0) return 0
  return Math.max(1.5, Math.round((cantidad / maximo) * 1000) / 10)
}

/** «75 % avanza · se pierden 3 (25 %)» entre una etapa y la anterior; null para la primera. */
export function textoTransicion(etapa: EtapaEmbudo): string | null {
  if (etapa.perdidas_desde_anterior === null) return null
  if (etapa.conversion_desde_anterior === null) return 'Sin datos: la etapa anterior no tiene postulaciones'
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
