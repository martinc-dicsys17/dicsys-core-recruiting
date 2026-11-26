import { keepPreviousData, useQuery } from '@tanstack/vue-query'
import { computed, type Ref } from 'vue'

import { dashboardRepository } from '../api/dashboard.repository'
import { parametrosApi } from '../filtros'
import type { FiltrosDashboard } from '../types'

/**
 * Métricas del período, área y seniority elegidos. Cambiar de vista no vuelve a pedir nada (las dos usan la misma
 * respuesta) y, al cambiar un filtro, se mantiene la respuesta anterior a la vista hasta que llega la nueva.
 */
export function useMetricasDashboard(filtros: Ref<FiltrosDashboard>) {
  const parametros = computed(() => parametrosApi(filtros.value))
  return useQuery({
    queryKey: computed(() => ['recruiting', 'dashboard', 'metricas', parametros.value]),
    queryFn: () => dashboardRepository.obtenerMetricas(parametros.value),
    placeholderData: keepPreviousData,
    // un 403 (sin el ítem o la cuenta del Manager Dashboard) no se reintenta
    retry: (intentos, error) => !(error instanceof Error && 'estado' in error && error.estado === 403) && intentos < 1,
  })
}
