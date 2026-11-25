import type { BlacklistItemApi, PersonaBlacklist } from './types'

/**
 * Fecha y hora UTC del backend (sin zona: «2026-11-25T02:30:00») como fecha local AAAA-MM-DD. Un ingreso a la
 * madrugada en UTC es todavía el día anterior en Argentina.
 */
export function fechaLocalIso(utc: string | null | undefined, zona?: string): string {
  if (!utc) return ''
  const fecha = new Date(/[zZ]|[+-]\d{2}:?\d{2}$/.test(utc) ? utc : `${utc}Z`)
  if (Number.isNaN(fecha.getTime())) return ''
  // en-CA da AAAA-MM-DD
  return new Intl.DateTimeFormat('en-CA', { year: 'numeric', month: '2-digit', day: '2-digit', timeZone: zona }).format(
    fecha,
  )
}

/** Un candidato del listado del backend con los nombres de la pantalla. */
export function personaDesdeApi(item: BlacklistItemApi, zona?: string): PersonaBlacklist {
  return {
    id: item.id,
    nombre: item.nombre,
    apellido: item.apellido ?? '',
    documento: item.dni ?? '',
    email: item.email ?? '',
    telefono: item.telefono ?? '',
    motivo: item.motivo_blacklist ?? 'Sin motivo',
    motivoId: item.motivo_blacklist_id,
    fechaAlta: fechaLocalIso(item.blacklist_date, zona),
  }
}

/** Estilo neutro de la etiqueta (PrimeVue Tag) y del punto de todos los motivos. */
export const ESTILO_MOTIVO = {
  etiqueta: 'bg-slate-100 text-slate-700 ring-slate-400/30',
  punto: 'bg-slate-500',
} as const

const FONDOS_AVATAR = [
  'from-bordo-700 to-dark-900',
  'from-bordo-600 to-bordo-800',
  'from-dark-800 to-dark-950',
  'from-rose-700 to-bordo-900',
  'from-bordo-800 to-slate-900',
] as const

/** Degradado del avatar: estable para cada persona (depende de su id). */
export function fondoAvatar(p: PersonaBlacklist): string {
  let suma = 0
  for (const letra of p.id) suma += letra.charCodeAt(0)
  return FONDOS_AVATAR[suma % FONDOS_AVATAR.length] ?? FONDOS_AVATAR[0]
}

export function iniciales(p: PersonaBlacklist): string {
  return `${p.nombre.charAt(0)}${p.apellido.charAt(0)}`.toUpperCase()
}

/** Fecha ISO (AAAA-MM-DD) en formato local, sin corrimiento por zona horaria. */
export function formatearFecha(iso: string, mes: 'short' | 'long' = 'short'): string {
  if (!iso) return 'Sin fecha'
  const [anio = 0, mesNumero = 1, dia = 1] = iso.split('-').map(Number)
  return new Intl.DateTimeFormat('es-AR', { day: '2-digit', month: mes, year: 'numeric' }).format(
    new Date(anio, mesNumero - 1, dia),
  )
}
