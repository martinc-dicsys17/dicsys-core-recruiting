import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { computed, type Ref } from 'vue'

import { pipelineRepository as repo } from '../api/pipeline.repository'
import type { Incorporacion } from '../types'
import { claveBusqueda } from './usePipelineBusqueda'

const clave = (busquedaId: string, candidatoId: string) =>
  ['recruiting', 'pipeline', 'incorporacion', busquedaId, candidatoId] as const

/**
 * Incorporación real de una postulación (la fecha en que la persona empezó a trabajar, distinta de llegar a Ingreso):
 * su estado y auditoría, y las acciones de confirmar y corregir. Se pide solo con el modal abierto. Al guardar se
 * refrescan la búsqueda (vacantes y estado) y la lista de candidatos del Pipeline.
 */
export function useIncorporacion(busquedaId: Ref<string>, candidatoId: Ref<string | null>) {
  const cliente = useQueryClient()
  const consulta = useQuery({
    queryKey: computed(() => clave(busquedaId.value, candidatoId.value ?? '')),
    queryFn: () => repo.incorporacion(busquedaId.value, candidatoId.value ?? ''),
    enabled: computed(() => !!candidatoId.value),
    retry: false,
    gcTime: 0,
  })
  const refrescar = async (resultado: Incorporacion) => {
    cliente.setQueryData(clave(busquedaId.value, resultado.candidato_id), resultado)
    await cliente.invalidateQueries({ queryKey: claveBusqueda(busquedaId.value) })
  }
  const confirmar = useMutation({
    mutationFn: (v: { candidatoId: string; fecha: string; motivo: string | null }) =>
      repo.confirmarIncorporacion(busquedaId.value, v.candidatoId, v.fecha, v.motivo),
    onSuccess: refrescar,
  })
  const corregir = useMutation({
    mutationFn: (v: { candidatoId: string; fecha: string; motivo: string }) =>
      repo.corregirIncorporacion(busquedaId.value, v.candidatoId, v.fecha, v.motivo),
    onSuccess: refrescar,
  })
  return { incorporacion: consulta, confirmar, corregir }
}
