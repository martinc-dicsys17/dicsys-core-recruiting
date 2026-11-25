import { ErrorApi, irAlLoginSiSesionVencida } from '../../candidato-nuevo/api/candidatos.repository'
import { personaDesdeApi } from '../presentacion'
import type { BlacklistItemApi, MotivoBlacklist, PersonaBlacklist } from '../types'

/**
 * Acceso a datos de Blacklist: todo va al backend real por el proxy /api/v1 de Flask, que agrega el token de la sesión.
 * Desde esta pantalla se consulta el listado y se reactiva una persona (se la quita de Blacklist); el ingreso se hace
 * desde la ficha del candidato.
 */
const API = '/api/v1/recruiting'
/** Máximo que acepta el backend por página. */
const POR_PAGINA = 100

interface PaginaBlacklist {
  items: BlacklistItemApi[]
  total_paginas: number
}

async function pedir<T>(ruta: string, opciones: RequestInit, porDefecto: string): Promise<T> {
  let respuesta: Response
  try {
    respuesta = await fetch(ruta, { ...opciones, headers: { Accept: 'application/json', ...opciones.headers } })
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
    throw new ErrorApi(typeof detalle === 'string' && detalle ? detalle : porDefecto, respuesta.status)
  }
  return cuerpo as T
}

/** Catálogo de motivos (tabla recruiting_motivos_blacklist). No hay textos fijos. */
export function listarMotivos(): Promise<MotivoBlacklist[]> {
  return pedir<MotivoBlacklist[]>(`${API}/blacklist/motivos`, {}, 'No se pudieron cargar los motivos.')
}

/**
 * Todas las personas en Blacklist. La búsqueda, el filtro por motivo y la paginación de la grilla se resuelven en el
 * navegador (como hasta ahora), así que se traen todas las páginas del backend.
 */
async function listar(): Promise<PersonaBlacklist[]> {
  const personas: PersonaBlacklist[] = []
  for (let pagina = 1; ; pagina++) {
    const datos = await pedir<PaginaBlacklist>(
      `${API}/blacklist?pagina=${pagina}&por_pagina=${POR_PAGINA}`,
      {},
      'No se pudo cargar la Blacklist.',
    )
    personas.push(...datos.items.map((item) => personaDesdeApi(item)))
    if (pagina >= datos.total_paginas) return personas
  }
}

async function reactivar(id: string): Promise<void> {
  await pedir<unknown>(
    `${API}/candidatos/${encodeURIComponent(id)}/blacklist`,
    { method: 'DELETE' },
    'No se pudo quitar a la persona de la Blacklist.',
  )
}

export const blacklistRepository = { listar, reactivar }
