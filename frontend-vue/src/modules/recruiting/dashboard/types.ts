/**
 * Respuesta de GET /api/v1/recruiting/dashboard/metricas (esquema RecruitingMetricas del backend).
 * Un valor null es «Sin datos» (no hay registros que medir); `disponible: false` es una métrica que el modelo de datos
 * actual no permite calcular. Las dos vistas (operativa y gerencial) usan esta misma respuesta.
 */

export type TipoPeriodo = 'mes' | 'trimestre' | 'anio'
export type Vista = 'operativa' | 'gerencial'

export interface PeriodoMetricas {
  clave: string
  tipo: TipoPeriodo
  anio: number
  numero: number | null
  etiqueta: string
  desde: string
  hasta: string
}

export interface CierreMes {
  mes: string
  busquedas_cerradas: number
  promedio_dias: number | null
}

export interface TiempoCierre {
  busquedas_cerradas: number
  promedio_dias: number | null
  ganadas_sin_registro_de_cierre: number
  cierres_inconsistentes: number
  evolucion: CierreMes[]
  criterio: string
}

export type ClaveEtapaEmbudo = 'postulados' | 'entrevistas' | 'ofertas' | 'ingresos'

export interface EtapaEmbudo {
  clave: ClaveEtapaEmbudo
  nombre: string
  descripcion: string
  cantidad: number
  porcentaje_del_inicio: number | null
  conversion_desde_anterior: number | null
  perdida_desde_anterior: number | null
  perdidas_desde_anterior: number | null
}

export interface EmbudoMes {
  mes: string
  postulados: number
  entrevistas: number
  ofertas: number
  ingresos: number
}

export interface Embudo {
  conversion_disponible: boolean
  motivo_no_disponible: string | null
  postulaciones: number
  postulaciones_sin_historial: number
  etapas: EtapaEmbudo[]
  mayor_caida: { desde: string; hasta: string; perdida_porcentaje: number; perdidas: number } | null
  distribucion_actual: { etapa: string; cantidad: number }[]
  evolucion: EmbudoMes[]
  criterio: string
}

export interface AceptacionOfertas {
  disponible: boolean
  tasa: number | null
  ofertas_realizadas: number | null
  ofertas_aceptadas: number | null
  motivo_no_disponible: string | null
  dato_necesario: string | null
  criterio: string
}

export interface Cancelacion {
  busquedas_abiertas: number
  canceladas: number
  suspendidas: number
  tasa: number | null
  historica_disponible: boolean
  limitacion: string
  criterio: string
}

export interface MetricasDashboard {
  filtros: { periodo: PeriodoMetricas; area: string | null; seniority: string | null }
  opciones: { areas: string[]; seniorities: string[]; anios: number[] }
  tiempo_cierre: TiempoCierre
  embudo: Embudo
  aceptacion_ofertas: AceptacionOfertas
  cancelacion: Cancelacion
  notas: string[]
}

/** Filtros de la pantalla. '' en área o seniority = todos. */
export interface FiltrosDashboard {
  tipo: TipoPeriodo
  anio: number
  /** Mes (1 a 12) o trimestre (1 a 4); null para el año. */
  numero: number | null
  area: string
  seniority: string
}

/** Una barra de un gráfico mensual: `valor` null es «Sin datos» para ese mes. */
export interface PuntoMensual {
  mes: string
  valor: number | null
  detalle: string[]
}
