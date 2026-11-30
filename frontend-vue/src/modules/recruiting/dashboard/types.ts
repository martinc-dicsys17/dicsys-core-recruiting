/**
 * Respuesta de GET /api/v1/recruiting/dashboard/metricas (esquema RecruitingMetricas del backend).
 * Un valor null es «Sin datos» (no hay registros que medir); `disponible: false` es una métrica que el modelo de datos
 * actual no permite calcular.
 */

export type TipoPeriodo = 'mes' | 'trimestre' | 'anio'

export interface PeriodoMetricas {
  clave: string
  /** `anio`: todos los meses (del año elegido o de todos). */
  tipo: TipoPeriodo
  /** null: todos los años. */
  anio: number | null
  numero: number | null
  etiqueta: string
  /** null con todos los años. */
  desde: string | null
  hasta: string | null
}

export interface CierreMes {
  /** AAAA-MM, AAAA-T1 a AAAA-T4 o AAAA, según la agrupación (fecha del cierre). */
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
  /** AAAA-MM, AAAA-T1 a AAAA-T4 o AAAA, según la agrupación (fecha en que la postulación entró al proceso). */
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
  conversion_total: number | null
  ingresos: number
  ofertas_desglose: { pendientes: number; aceptadas: number; rechazadas: number }
  ofertas_historicas_sin_registro: number
  advertencias: string[]
  distribucion_actual: { etapa: string; cantidad: number }[]
  evolucion: EmbudoMes[]
  criterio: string
}

export interface AceptacionOfertas {
  /** False cuando no hay ofertas enviadas en el período con esos filtros. */
  disponible: boolean
  tasa: number | null
  /** Total de ofertas enviadas (Pendientes, Aceptadas y Rechazadas). */
  ofertas_realizadas: number | null
  ofertas_aceptadas: number | null
  ofertas_pendientes: number | null
  ofertas_rechazadas: number | null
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

/** Los filtros con los que el backend calculó la respuesta. */
export interface FiltrosAplicados {
  periodo: PeriodoMetricas
  area: string | null
  seniority: string | null
  agrupacion: Agrupacion
}

export interface MetricasDashboard {
  filtros: FiltrosAplicados
  opciones: { areas: string[]; seniorities: string[]; anios: number[] }
  tiempo_cierre: TiempoCierre
  embudo: Embudo
  aceptacion_ofertas: AceptacionOfertas
  cancelacion: Cancelacion
  /** Volumen de búsquedas e ingresos por mes: solo para el rol Administrador (null para el rol Usuario). */
  gerencial: Gerencial | null
  notas: string[]
}

export interface VolumenMes {
  mes: string
  abiertas: number
  cerradas: number
  canceladas: number
  suspendidas: number
}

export interface Gerencial {
  volumen: VolumenMes[]
  ingresos: { mes: string; ingresos: number }[]
  criterio_volumen: string
  criterio_ingresos: string
}

/** Lo que el dashboard usa de GET /recruiting/manager-dashboard (análisis de usuarios externos, solo administradores). */
export interface ResumenExternos {
  postulaciones: number
  candidatos_unicos: number
  avanzaron: number
  tasa_avance: number | null
  entrevista: number
  contratados: number
  descartados: number
}

export interface ExternoAnalisis extends ResumenExternos {
  usuario_id: string
  nombre: string
  tipo: string
  busquedas_asignadas: number
}

export interface AnalisisExternos {
  resumen: ResumenExternos
  externos: ExternoAnalisis[]
  alertas: { tipo: string; severidad: 'alta' | 'media' | 'baja'; usuario_id: string; externo: string; mensaje: string }[]
}

/** Una línea de un gráfico de líneas: un valor por mes (null es «Sin datos» y corta la línea). */
export interface SerieLinea {
  nombre: string
  color: string
  valores: (number | null)[]
}

/** Filtros de la pantalla. null en mes y trimestre o en año = todos; '' en área o seniority = todos. */
/** Cómo se agrupan las evoluciones del tiempo de cierre y del embudo. */
export type Agrupacion = 'mes' | 'trimestre' | 'anio'

export interface FiltrosDashboard {
  /** Mes (1 a 12); null: todos los meses (o el trimestre elegido). */
  mes: number | null
  /** Trimestre (1 a 4), excluyente con el mes; null: ninguno. */
  trimestre: number | null
  /** null: todos los años. */
  anio: number | null
  area: string
  seniority: string
  agrupacion: Agrupacion
}

/** Una barra de un gráfico mensual: `valor` null es «Sin datos» para ese mes. */
export interface PuntoMensual {
  mes: string
  valor: number | null
  detalle: string[]
}
