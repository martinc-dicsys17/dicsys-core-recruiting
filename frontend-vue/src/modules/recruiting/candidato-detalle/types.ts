/**
 * Tipos de la ficha del candidato. Reflejan CandidatoResponse (backend/modules/recruiting/schemas.py).
 * «disponibilidad» y «observaciones» se guardan desde la revisión 0010; un candidato anterior las trae vacías y se
 * muestran con sus valores por defecto («Inmediata» y sin observaciones).
 */
export interface CandidatoDetalle {
  id: string
  nombre: string
  apellido?: string | null
  email?: string | null
  telefono?: string | null
  ubicacion?: string | null
  provincia_id?: number | null
  ciudad_id?: number | null
  dni?: string | null
  /** AAAA-MM-DD */
  fecha_nacimiento?: string | null
  linkedin_url?: string | null
  cv_url?: string | null
  headline?: string | null
  seniority?: string | null
  modalidad?: string | null
  skills?: string[] | null
  habilidades?: string[] | null
  pretension_salarial?: number | string | null
  moneda?: string | null
  moneda_pretension?: string | null
  estado?: string | null
  fuente?: string | null
  disponibilidad?: string | null
  observaciones?: string | null
  /** Blacklist: situación vigente, fecha UTC sin zona del último movimiento y motivo del último ingreso. */
  is_blacklist?: boolean
  blacklist_date?: string | null
  motivo_blacklist_id?: number | null
  motivo_blacklist?: string | null
}
