import { keepPreviousData, useQuery } from '@tanstack/vue-query'
import { computed, type ComputedRef, type Ref } from 'vue'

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
    // un 403 (sin el ítem) no se reintenta
    retry: (intentos, error) => !(error instanceof Error && 'estado' in error && error.estado === 403) && intentos < 1,
  })
}

/**
 * Análisis de usuarios externos para el rango de fechas del período. Lo usa solo la sección del Manager Dashboard (rol
 * Administrador, al que el backend le manda la sección completa); la API también exige ese rol.
 */
export function useAnalisisExternos(rango: ComputedRef<{ desde: string | null; hasta: string | null }>) {
  return useQuery({
    queryKey: computed(() => ['recruiting', 'dashboard', 'externos', rango.value.desde, rango.value.hasta]),
    queryFn: () => dashboardRepository.obtenerAnalisisExternos(rango.value.desde, rango.value.hasta),
    placeholderData: keepPreviousData,
    retry: false,
  })
}
