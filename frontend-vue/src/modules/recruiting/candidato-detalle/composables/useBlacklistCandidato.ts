import { useMutation, useQueryClient } from '@tanstack/vue-query'
import type { Ref } from 'vue'

import { CLAVE_LISTADO } from '../../candidatos/composables/useListadoCandidatos'
import { agregarABlacklist, quitarDeBlacklist } from '../api/candidato.repository'
import type { CandidatoDetalle } from '../types'

/**
 * Ingreso y salida de Blacklist desde la ficha (TanStack Query). La respuesta del backend es la ficha actualizada: se
 * guarda en la consulta del candidato (sin recargar la página) y se invalida el listado de la pantalla Blacklist. El
 * listado de la grilla de Candidatos se descarta (no solo se invalida) para que, al volver, no se vea ni un instante
 * la versión anterior desde la caché. Si falla, se vuelve a pedir la ficha por si el estado cambió en otro lado (por
 * ejemplo, un 409).
 */
export function useBlacklistCandidato(id: Ref<string>) {
  const cliente = useQueryClient()
  const claveFicha = () => ['recruiting', 'candidato-detalle', id.value]

  function alTerminar(ficha: CandidatoDetalle): void {
    cliente.setQueryData(claveFicha(), ficha)
    void cliente.invalidateQueries({ queryKey: ['recruiting', 'blacklist'], exact: true })
    cliente.removeQueries({ queryKey: CLAVE_LISTADO })
  }
  function alFallar(): void {
    void cliente.invalidateQueries({ queryKey: claveFicha() })
  }

  const agregar = useMutation({
    mutationFn: (motivoId: number) => agregarABlacklist(id.value, motivoId),
    onSuccess: alTerminar,
    onError: alFallar,
  })

  const quitar = useMutation({
    mutationFn: () => quitarDeBlacklist(id.value),
    onSuccess: alTerminar,
    onError: alFallar,
  })

  return { agregar, quitar }
}
