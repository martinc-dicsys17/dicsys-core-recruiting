import { keepPreviousData, useQuery } from '@tanstack/vue-query'
import { computed, type ComputedRef, type Ref } from 'vue'

import { dashboardRepository } from '../api/dashboard.repository'
import { parametrosApi } from '../filtros'
import type { FiltrosAplicados, FiltrosDashboard } from '../types'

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
    // un 403 (sin el ítem) no se reintenta
    retry: (intentos, error) => !(error instanceof Error && 'estado' in error && error.estado === 403) && intentos < 1,
  })
}

/**
 * Análisis de usuarios externos para el período, el área y el seniority elegidos (los mismos que usa el dashboard).
 * Lo usa solo la sección del Manager Dashboard (rol Administrador, al que el backend le manda la sección completa); la
 * API también exige ese rol.
 */
export function useAnalisisExternos(filtros: ComputedRef<FiltrosAplicados>) {
  return useQuery({
    queryKey: computed(() => [
      'recruiting',
      'dashboard',
      'externos',
      filtros.value.periodo.clave,
      filtros.value.area,
      filtros.value.seniority,
    ]),
    queryFn: () =>
      dashboardRepository.obtenerAnalisisExternos(filtros.value.periodo.clave, filtros.value.area, filtros.value.seniority),
    placeholderData: keepPreviousData,
    retry: false,
  })
}
