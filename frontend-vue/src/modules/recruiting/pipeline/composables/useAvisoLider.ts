import { useQuery } from '@tanstack/vue-query'
import { computed, type Ref } from 'vue'

import { pipelineRepository as repo } from '../api/pipeline.repository'

/** Líder de la búsqueda y si se le avisará por mail. Se pide solo con el modal «Mover Etapa» abierto. */
export function useAvisoLider(busquedaId: Ref<string>, habilitado: Ref<boolean>) {
  return useQuery({
    queryKey: computed(() => ['recruiting', 'pipeline', 'aviso-lider', busquedaId.value]),
    queryFn: () => repo.avisoLider(busquedaId.value),
    enabled: habilitado,
    retry: false,
    gcTime: 0,
  })
}
