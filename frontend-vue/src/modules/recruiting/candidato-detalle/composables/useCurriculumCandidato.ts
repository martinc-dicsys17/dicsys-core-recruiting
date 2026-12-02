import { useMutation } from '@tanstack/vue-query'
import type { Ref } from 'vue'

import { descargarCurriculum, guardarArchivo } from '../api/candidato.repository'

/** Genera la currícula del candidato en el backend y la descarga (TanStack Query: da el estado «generando»). */
export function useCurriculumCandidato(id: Ref<string>) {
  return useMutation({
    mutationFn: async () => guardarArchivo(await descargarCurriculum(id.value)),
  })
}
