import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { computed, type Ref } from 'vue'

import { pipelineRepository as repo } from '../api/pipeline.repository'
import type { Oferta } from '../types'

const clave = (busquedaId: string) => ['recruiting', 'pipeline', 'ofertas', busquedaId] as const

/**
 * Ofertas registradas de una búsqueda y las acciones de registrar y responder. Solo se piden si el usuario puede operar
 * (el grupo EXTERNOS no ve ofertas: el backend responde 403). Al guardar se recarga la lista.
 */
export function useOfertas(busquedaId: Ref<string>, habilitado: Ref<boolean>) {
  const cliente = useQueryClient()
  const consulta = useQuery({
    queryKey: computed(() => clave(busquedaId.value)),
    queryFn: () => repo.ofertasDeBusqueda(busquedaId.value),
    enabled: habilitado,
    retry: false,
    gcTime: 0,
  })
  const refrescar = () => cliente.invalidateQueries({ queryKey: clave(busquedaId.value) })
  const registrar = useMutation({
    mutationFn: (v: { candidatoId: string; fechaEnvio: string }) =>
      repo.registrarOferta(busquedaId.value, v.candidatoId, v.fechaEnvio),
    onSuccess: refrescar,
  })
  const responder = useMutation({
    mutationFn: (v: { ofertaId: string; estado: 'Aceptada' | 'Rechazada'; fechaRespuesta: string }) =>
      repo.responderOferta(v.ofertaId, v.estado, v.fechaRespuesta),
    onSuccess: refrescar,
  })
  const ofertas = computed<Oferta[]>(() => consulta.data.value ?? [])
  return { ofertas, registrar, responder }
}

/** Ofertas de un candidato, de la más reciente a la más antigua (la lista de la búsqueda ya viene así). */
export const ofertasDe = (ofertas: Oferta[], candidatoId: string): Oferta[] =>
  ofertas.filter((o) => o.candidato_id === candidatoId)

/** La oferta más reciente de un candidato: es la que marca su estado en la fila. */
export const ultimaOferta = (ofertas: Oferta[], candidatoId: string): Oferta | undefined =>
  ofertasDe(ofertas, candidatoId)[0]

export function fechaLocalISO(fecha = new Date()): string {
  const mes = String(fecha.getMonth() + 1).padStart(2, '0')
  const dia = String(fecha.getDate()).padStart(2, '0')
  return `${fecha.getFullYear()}-${mes}-${dia}`
}

export function fechaCorta(iso: string): string {
  const [anio, mes, dia] = iso.split('-')
  return `${dia}/${mes}/${anio}`
}
