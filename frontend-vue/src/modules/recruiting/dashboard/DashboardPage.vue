<script setup lang="ts">
import { BarChart3 } from '@lucide/vue'
import Button from 'primevue/button'
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AnalisisExternos from './components/AnalisisExternos.vue'
import BarraFiltros from './components/BarraFiltros.vue'
import EvolucionYVolumen from './components/EvolucionYVolumen.vue'
import VistaOperativa from './components/VistaOperativa.vue'
import { useMetricasDashboard } from './composables/useMetricasDashboard'
import { filtrosDesdeQuery, filtrosPorDefecto, queryDesdeFiltros, resumenFiltros } from './filtros'
import type { FiltrosDashboard } from './types'

/**
 * Dashboard de Recruiting: métricas del área con filtros de período, área y seniority, todo en una pantalla. Los filtros
 * viven en la URL: se pueden compartir. El rol Administrador de Dicsys Core ve el Manager Dashboard: además, el
 * volumen de búsquedas, los ingresos y la evolución por mes, y el análisis de usuarios externos. Lo decide el backend
 * por el rol: manda `gerencial` solo a ese rol (el rol Usuario ve el Dashboard normal).
 */
const ruta = useRoute()
const router = useRouter()
const hoy = new Date()

const filtros = computed(() => filtrosDesdeQuery(ruta.query, hoy))
const metricas = useMetricasDashboard(filtros)
const datos = computed(() => metricas.data.value)
const actualizando = computed(() => metricas.isFetching.value && metricas.isPlaceholderData.value)
const error = computed(() => (metricas.isError.value && !datos.value ? metricas.error.value : null))
const sinAcceso = computed(() => error.value !== null && 'estado' in error.value && error.value.estado === 403)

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
          class="flex h-12 w-12 items-center justify-center rounded-2xl bg-linear-to-br from-primary-500 to-primary-800 text-white shadow-sm"
        >
          <BarChart3 class="h-6 w-6" />
        </span>
        <div>
          <h1 class="text-3xl font-bold text-dark-900">Dashboard Recruiting</h1>
          <p class="mt-0.5 text-sm text-dark-500">Métricas del área: cierre de búsquedas, conversión, ofertas y cancelación</p>
        </div>
      </div>
    </header>

    <BarraFiltros :filtros="filtros" :opciones="datos?.opciones" :hoy="hoy" @cambiar="cambiarFiltros" @restablecer="restablecer" />

    <p v-if="datos" class="-mt-1 px-1 text-right text-xs text-dark-500" data-testid="resumen-filtros">
      <span class="font-semibold text-dark-700">{{ resumenFiltros(datos.filtros.periodo.etiqueta, datos.filtros.area, datos.filtros.seniority) }}</span>
      <template v-if="datos.filtros.periodo.desde && datos.filtros.periodo.hasta">
        · del {{ fechaCorta(datos.filtros.periodo.desde) }} al {{ fechaCorta(datos.filtros.periodo.hasta) }}
      </template>
    </p>

    <div v-if="sinAcceso" class="rounded-2xl border border-dark-100 bg-white px-6 py-12 text-center shadow-soft" data-testid="dashboard-sin-acceso">
      <p class="text-sm text-dark-600">{{ error?.message }}</p>
      <a href="/recruiting/dashboard" class="mt-3 inline-block text-sm font-medium text-primary-600 hover:underline">Ir a mi dashboard</a>
    </div>

    <div v-else-if="error" class="rounded-2xl border border-dark-100 bg-white px-6 py-12 text-center shadow-soft" data-testid="dashboard-error">
      <p class="mb-3 text-sm text-dark-600">{{ error.message }}</p>
      <Button label="Reintentar" size="small" @click="metricas.refetch()" />
    </div>

    <div v-else-if="!datos" class="grid grid-cols-[repeat(auto-fit,minmax(15rem,1fr))] gap-4" aria-busy="true" aria-label="Cargando métricas">
      <div v-for="n in 4" :key="n" class="h-36 animate-pulse rounded-2xl border border-dark-100 bg-white"></div>
    </div>

    <div
      v-else
      class="transition-opacity duration-200"
      :class="actualizando ? 'pointer-events-none opacity-60' : ''"
      :aria-busy="actualizando"
    >
      <VistaOperativa :datos="datos" :completo="!!datos.gerencial" />
      <template v-if="datos.gerencial">
        <EvolucionYVolumen class="mt-6" :datos="datos" :gerencial="datos.gerencial" />
        <AnalisisExternos class="mt-6" :periodo="datos.filtros.periodo" />
      </template>

      <ul class="mt-4 space-y-0.5 text-xs text-dark-400" data-testid="dashboard-notas">
        <li v-for="nota in datos.notas" :key="nota">{{ nota }}</li>
      </ul>
    </div>
  </div>
</template>
