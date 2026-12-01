import type { ClienteApi } from './api'

/** Fecha de hoy en Argentina (la que usa el backend para validar que una incorporación no sea futura), AAAA-MM-DD. */
export const hoyArgentina = (): string => new Date().toLocaleDateString('en-CA', { timeZone: 'America/Argentina/Buenos_Aires' })

let secuencia = 0

/**
 * Lleva a una persona nueva hasta Ingreso en la búsqueda (por la API real, sin pasar por la interfaz) y, si se pide,
 * confirma su incorporación. Devuelve su id y nombre completo para localizarla en las pantallas.
 */
export async function personaEnIngreso(
  api: ClienteApi,
  busquedaId: string,
  opciones: { confirmar?: boolean; prefijo?: string } = {},
): Promise<{ id: string; nombre: string; email: string }> {
  const prefijo = opciones.prefijo ?? 'Ingr'
  secuencia += 1
  const apellido = `${prefijo}${Date.now().toString(36)}${secuencia}`
  const email = `${prefijo.toLowerCase()}.${apellido.toLowerCase()}@example.com`
  const c = await api.post<{ id: string }>('/recruiting/candidatos', {
    nombre: 'Persona',
    apellido,
    email,
    telefono: '+5493515550177',
    seniority: 'Senior',
  })
  await api.put(`/recruiting/oportunidades/${busquedaId}/candidatos/${c.id}/etapa`, {
    etapa_actual: 'Ingreso',
    estado: 'Ingreso confirmado',
  })
  if (opciones.confirmar) {
    await api.post(`/recruiting/oportunidades/${busquedaId}/candidatos/${c.id}/incorporacion`, {
      fecha_incorporacion: hoyArgentina(),
    })
  }
  return { id: c.id, nombre: `Persona ${apellido}`, email }
}

/** Gana una búsqueda por el camino real: confirma tantas incorporaciones como vacantes tiene (se cierra sola). */
export async function ganarBusqueda(api: ClienteApi, busquedaId: string, vacantes: number): Promise<void> {
  for (let i = 0; i < vacantes; i++) await personaEnIngreso(api, busquedaId, { confirmar: true, prefijo: 'Gan' })
}
