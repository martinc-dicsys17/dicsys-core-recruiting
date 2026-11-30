<script setup lang="ts">
import { AlertCircle, BarChart3, CalendarRange, Info, LineChart, Lock } from '@lucide/vue'
import Button from 'primevue/button'
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useSessionStore } from '@/core/stores/session'

import BarraFiltros from './components/BarraFiltros.vue'
import VistaManager from './components/VistaManager.vue'
import VistaOperativa from './components/VistaOperativa.vue'
import { useMetricasDashboard } from './composables/useMetricasDashboard'
import { filtrosDesdeQuery, filtrosPorDefecto, permiteAgrupar, queryDesdeFiltros, resumenFiltros } from './filtros'
import type { FiltrosDashboard } from './types'

/**
 * Dashboard de Recruiting y Manager Dashboard, en la misma URL. Qué dashboard ve cada uno lo decide el backend por el
 * rol de Dicsys Core (Usuario.rol, el mismo criterio que require_admin): al rol Administrador le manda la sección
 * `gerencial` y la pantalla arma el Manager Dashboard (VistaManager); al rol Usuario no se la manda y ve el Dashboard
 * de Recruiting (VistaOperativa). Mientras llega la respuesta, el encabezado usa el rol de la sesión de Flask solo para
 * no parpadear; el contenido sale siempre de la API. Los filtros viven en la URL: se pueden compartir.
 */
const ruta = useRoute()
const router = useRouter()
const sesion = useSessionStore()
const hoy = new Date()

// La agrupación de las evoluciones solo la elige (y la ve) el rol Administrador, y solo con un período de más de un mes;
// en cualquier otro caso se ven meses
const filtros = computed(() => {
  const desdeUrl = filtrosDesdeQuery(ruta.query, hoy)
  return sesion.esAdmin && permiteAgrupar(desdeUrl) ? desdeUrl : { ...desdeUrl, agrupacion: 'mes' as const }
})
const metricas = useMetricasDashboard(filtros)
const datos = computed(() => metricas.data.value)
const actualizando = computed(() => metricas.isFetching.value && metricas.isPlaceholderData.value)
const error = computed(() => (metricas.isError.value && !datos.value ? metricas.error.value : null))
const sinAcceso = computed(() => error.value !== null && 'estado' in error.value && error.value.estado === 403)
const esManager = computed(() => (datos.value ? datos.value.gerencial !== null : sesion.esAdmin))

const cambiarFiltros = (nuevos: FiltrosDashboard) => void router.push({ query: queryDesdeFiltros(nuevos) })
const restablecer = () => cambiarFiltros(filtrosPorDefecto(hoy))

function fechaCorta(iso: string): string {
  const [anio, mes, dia] = iso.split('-')
  return `${dia}/${mes}/${anio}`
}
</script>

<template>
  <div class="animate-fade-in space-y-5" data-testid="recruiting-dashboard-metricas">
    <header class="flex flex-wrap items-center justify-between gap-4">
      <div class="flex items-center gap-4">
        <span
          class="flex h-13 w-13 items-center justify-center rounded-2xl text-white shadow-md"
          :class="esManager ? 'bg-linear-to-br from-primary-700 to-accent-purple' : 'bg-linear-to-br from-primary-500 to-accent-cyan'"
        >
          <component :is="esManager ? LineChart : BarChart3" class="h-6 w-6" />
        </span>
        <div>
          <div class="flex items-center gap-2.5">
            <h1 class="text-3xl font-extrabold tracking-tight text-dark-900">
              {{ esManager ? 'Manager Dashboard' : 'Dashboard Recruiting' }}
            </h1>
            <span
              class="rounded-full px-2.5 py-0.5 text-xs font-bold tracking-wide ring-1"
              :class="
                esManager
                  ? 'bg-accent-purple-50 text-accent-purple-700 ring-accent-purple-100'
                  : 'bg-accent-cyan-50 text-accent-cyan-800 ring-accent-cyan-100'
              "
              data-testid="dashboard-tipo"
            >
              {{ esManager ? 'Gestión' : 'Operativo' }}
            </span>
          </div>
          <p class="mt-0.5 text-sm text-dark-500">
            {{
              esManager
                ? 'Resultados, tendencias y equipo externo de Recruiting para la supervisión del área'
                : 'Tu situación operativa: postulaciones, conversión, cierre de búsquedas y cancelación'
            }}
          </p>
        </div>
      </div>

      <p
        v-if="datos"
        class="inline-flex items-center gap-2 rounded-full border border-primary-100 bg-white px-4 py-2 text-sm text-dark-600 shadow-sm"
        data-testid="resumen-filtros"
      >
        <CalendarRange class="h-4 w-4 text-primary-500" />
        <span class="font-semibold text-dark-800">{{
          resumenFiltros(datos.filtros.periodo.etiqueta, datos.filtros.area, datos.filtros.seniority)
        }}</span>
        <template v-if="datos.filtros.periodo.desde && datos.filtros.periodo.hasta">
          <span class="text-dark-400">·</span>
          <span class="tabular-nums">{{ fechaCorta(datos.filtros.periodo.desde) }} al {{ fechaCorta(datos.filtros.periodo.hasta) }}</span>
        </template>
      </p>
    </header>

    <BarraFiltros :filtros="filtros" :opciones="datos?.opciones" :hoy="hoy" :con-agrupacion="esManager" @cambiar="cambiarFiltros" @restablecer="restablecer" />

    <div
      v-if="sinAcceso"
      class="flex flex-col items-center rounded-2xl border border-dark-200 bg-white px-6 py-12 text-center shadow-soft"
      data-testid="dashboard-sin-acceso"
    >
      <span class="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-dark-100 text-dark-500"><Lock class="h-5 w-5" /></span>
      <p class="text-sm text-dark-600">{{ error?.message }}</p>
      <a href="/recruiting/dashboard" class="mt-3 inline-block text-sm font-semibold text-primary-600 hover:underline">Ir a mi dashboard</a>
    </div>

    <div
      v-else-if="error"
      class="flex flex-col items-center rounded-2xl border border-accent-orange-100 bg-white px-6 py-12 text-center shadow-soft"
      data-testid="dashboard-error"
    >
      <span class="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-accent-orange-50 text-accent-orange-800">
        <AlertCircle class="h-5 w-5" />
      </span>
      <p class="mb-4 text-sm text-dark-600">{{ error.message }}</p>
      <Button label="Reintentar" size="small" @click="metricas.refetch()" />
    </div>

    <div v-else-if="!datos" class="space-y-6" aria-busy="true" aria-label="Cargando métricas">
      <div class="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div v-for="n in 4" :key="n" class="h-40 animate-pulse rounded-2xl border border-dark-100 bg-white"></div>
      </div>
      <div class="grid grid-cols-3 gap-6">
        <div class="col-span-2 h-80 animate-pulse rounded-2xl border border-dark-100 bg-white"></div>
        <div class="h-80 animate-pulse rounded-2xl border border-dark-100 bg-white"></div>
      </div>
    </div>

    <div
      v-else
      class="transition-opacity duration-200"
      :class="actualizando ? 'pointer-events-none opacity-60' : ''"
      :aria-busy="actualizando"
    >
      <VistaManager v-if="datos.gerencial" :datos="datos" :gerencial="datos.gerencial" />
      <VistaOperativa v-else :datos="datos" />

      <ul class="mt-8 space-y-1 border-t border-dark-200 pt-4 text-xs text-dark-500" data-testid="dashboard-notas">
        <li v-for="nota in datos.notas" :key="nota" class="flex gap-1.5"><Info class="mt-0.5 h-3.5 w-3.5 shrink-0" /> {{ nota }}</li>
      </ul>
    </div>
  </div>
</template>
