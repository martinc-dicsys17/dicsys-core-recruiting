import { useQuery } from '@tanstack/vue-query'
import { computed, type Ref } from 'vue'

import { listarMotivos } from '../api/blacklist.repository'

/**
 * Catálogo de motivos de Blacklist (TanStack Query). Casi no cambia: se mantiene fresco 10 minutos.
 * `habilitado` permite pedirlo recién cuando hace falta (por ejemplo, al abrir el modal de la ficha).
 */
export function useMotivosBlacklist(habilitado?: Ref<boolean>) {
  const motivos = useQuery({
    queryKey: ['recruiting', 'blacklist', 'motivos'],
    queryFn: listarMotivos,
    staleTime: 10 * 60 * 1000,
    enabled: computed(() => habilitado?.value ?? true),
  })
  return { motivos }
}
