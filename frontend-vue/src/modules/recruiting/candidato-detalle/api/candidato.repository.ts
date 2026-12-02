import { ErrorApi, irAlLoginSiSesionVencida } from '../../candidato-nuevo/api/candidatos.repository'
import { MENSAJE_CANDIDATO_NO_DISPONIBLE, nombreDeContentDisposition } from '../presentacion'
import type { CandidatoDetalle } from '../types'

/**
 * Datos de la ficha: el candidato sale del backend real por el proxy /api/v1 de Flask (que agrega el token de la
 * sesión). Los catálogos de ubicación y perfiles de puesto se piden con el repositorio de Nuevo Candidato.
 */
export async function obtenerCandidato(id: string): Promise<CandidatoDetalle> {
  let respuesta: Response
  try {
    respuesta = await fetch(`/api/v1/recruiting/candidatos/${id}`, { headers: { Accept: 'application/json' } })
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
  if (!respuesta.ok || !cuerpo || typeof cuerpo !== 'object') {
    const detalle = (cuerpo as { detail?: unknown } | null)?.detail
    throw new ErrorApi(
      typeof detalle === 'string' && detalle ? detalle : MENSAJE_CANDIDATO_NO_DISPONIBLE,
      respuesta.status,
    )
  }
  return cuerpo as CandidatoDetalle
}

async function enviarBlacklist(id: string, opciones: RequestInit, porDefecto: string): Promise<CandidatoDetalle> {
  let respuesta: Response
  try {
    respuesta = await fetch(`/api/v1/recruiting/candidatos/${encodeURIComponent(id)}/blacklist`, {
      ...opciones,
      headers: { Accept: 'application/json', ...opciones.headers },
    })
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
  if (!respuesta.ok || !cuerpo || typeof cuerpo !== 'object') {
    const detalle = (cuerpo as { detail?: unknown } | null)?.detail
    throw new ErrorApi(typeof detalle === 'string' && detalle ? detalle : porDefecto, respuesta.status)
  }
  return cuerpo as CandidatoDetalle
}

/** Ingresa el candidato a la Blacklist con un motivo del catálogo; devuelve la ficha actualizada. */
export function agregarABlacklist(id: string, motivoBlacklistId: number): Promise<CandidatoDetalle> {
  return enviarBlacklist(
    id,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ motivo_blacklist_id: motivoBlacklistId }),
    },
    'No se pudo agregar el candidato a la Blacklist.',
  )
}

/** Quita al candidato de la Blacklist (lo reactiva); devuelve la ficha actualizada. */
export function quitarDeBlacklist(id: string): Promise<CandidatoDetalle> {
  return enviarBlacklist(id, { method: 'DELETE' }, 'No se pudo quitar el candidato de la Blacklist.')
}

/** Currícula en PDF del candidato, armada por el backend con los datos de su ficha. */
export interface CurriculumDescargado {
  blob: Blob
  nombre: string
}

export async function descargarCurriculum(id: string): Promise<CurriculumDescargado> {
  const mensaje = 'No se pudo generar la currícula. Intentá nuevamente'
  let respuesta: Response
  try {
    respuesta = await fetch(`/api/v1/recruiting/candidatos/${encodeURIComponent(id)}/curriculum`, {
      headers: { Accept: 'application/pdf' },
    })
  } catch {
    throw new ErrorApi('Error de conexión con el servidor. Reintentá en unos momentos.', 0)
  }
  irAlLoginSiSesionVencida(respuesta.status)
  if (!respuesta.ok) {
    let detalle: unknown = null
    try {
      detalle = ((await respuesta.json()) as { detail?: unknown } | null)?.detail
    } catch {
      // cuerpo vacío o que no es JSON
    }
    throw new ErrorApi(typeof detalle === 'string' && detalle ? detalle : mensaje, respuesta.status)
  }
  const blob = await respuesta.blob()
  const nombre = nombreDeContentDisposition(respuesta.headers.get('content-disposition')) ?? 'Curriculum.pdf'
  return { blob, nombre }
}

/** Inicia la descarga de un archivo ya en memoria (enlace temporal; no abre ni navega nada). */
export function guardarArchivo({ blob, nombre }: CurriculumDescargado): void {
  const url = URL.createObjectURL(blob)
  const enlace = document.createElement('a')
  enlace.href = url
  enlace.download = nombre
  document.body.appendChild(enlace)
  enlace.click()
  enlace.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
