/**
 * Modelo de la pantalla Blacklist (personas no entrevistables): candidatos con is_blacklist = true.
 * Refleja BlacklistItem (backend/modules/recruiting/schemas.py), adaptado a los nombres de la pantalla.
 */

/** Motivo del catálogo (GET /recruiting/blacklist/motivos). */
export interface MotivoBlacklist {
  id: number
  motivo: string
}

/** Un candidato de GET /recruiting/blacklist, tal como lo devuelve el backend. */
export interface BlacklistItemApi {
  id: string
  codigo: string | null
  nombre: string
  apellido: string
  dni: string | null
  email: string
  telefono: string | null
  motivo_blacklist_id: number | null
  motivo_blacklist: string | null
  /** Fecha y hora UTC del ingreso, sin zona (AAAA-MM-DDTHH:MM:SS). */
  blacklist_date: string | null
}

export interface PersonaBlacklist {
  /** Id del candidato. */
  id: string
  nombre: string
  apellido: string
  documento: string
  email: string
  telefono: string
  /** Texto del motivo, tal cual figura en el catálogo. */
  motivo: string
  motivoId: number | null
  /** Fecha local del ingreso (AAAA-MM-DD). */
  fechaAlta: string
}
