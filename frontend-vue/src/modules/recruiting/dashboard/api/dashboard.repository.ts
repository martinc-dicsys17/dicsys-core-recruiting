import { ErrorApi, irAlLoginSiSesionVencida } from '../../candidato-nuevo/api/candidatos.repository'
import type { MetricasDashboard } from '../types'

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

export const dashboardRepository = { obtenerMetricas }
