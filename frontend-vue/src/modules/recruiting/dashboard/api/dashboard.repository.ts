import { ErrorApi, irAlLoginSiSesionVencida } from '../../candidato-nuevo/api/candidatos.repository'
import type { AnalisisExternos, MetricasDashboard } from '../types'

/**
 * Acceso a datos del Dashboard de Recruiting: las métricas se calculan en el backend (consultas agregadas) y llegan
 * por el proxy /api/v1 de Flask, que agrega el token de la sesión. La pantalla no trae registros sueltos.
 */
const API = '/api/v1/recruiting'

export { ErrorApi }

async function obtenerMetricas(parametros: string): Promise<MetricasDashboard> {
  let respuesta: Response
  try {
    respuesta = await fetch(`${API}/dashboard/metricas?${parametros}`, { headers: { Accept: 'application/json' } })
  } catch {
    throw new ErrorApi('Error de conexión con el servidor. Reintentá en unos momentos.', 0)
  }
  irAlLoginSiSesionVencida(respuesta.status)
  let cuerpo: unknown = null
  try {
    cuerpo = await respuesta.json()
  } catch {
    // cuerpo vacío o que no es JSON
  }
  if (!respuesta.ok) {
    const detalle = (cuerpo as { detail?: unknown } | null)?.detail
    throw new ErrorApi(
      typeof detalle === 'string' && detalle ? detalle : 'No se pudieron cargar las métricas de Recruiting.',
      respuesta.status,
    )
  }
  return cuerpo as MetricasDashboard
}

/**
 * Análisis de usuarios externos (lo que era el Manager Dashboard): la misma API, que exige administrador. Se le pasan
 * los filtros generales tal cual (período en el formato de la API, área y seniority).
 */
async function obtenerAnalisisExternos(
  periodo: string,
  area: string | null,
  seniority: string | null,
): Promise<AnalisisExternos> {
  const parametros = new URLSearchParams({ periodo })
  if (area) parametros.set('area', area)
  if (seniority) parametros.set('seniority', seniority)
  let respuesta: Response
  try {
    respuesta = await fetch(`${API}/manager-dashboard?${parametros}`, { headers: { Accept: 'application/json' } })
  } catch {
    throw new ErrorApi('Error de conexión con el servidor. Reintentá en unos momentos.', 0)
  }
  irAlLoginSiSesionVencida(respuesta.status)
  if (!respuesta.ok) throw new ErrorApi('No se pudo cargar el análisis de usuarios externos.', respuesta.status)
  return (await respuesta.json()) as AnalisisExternos
}

export const dashboardRepository = { obtenerMetricas, obtenerAnalisisExternos }
