<script setup lang="ts">
import { BarChart3, Bell, Briefcase, LayoutDashboard } from '@lucide/vue'
import Button from 'primevue/button'
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import BarraFiltros from './components/BarraFiltros.vue'
import VistaGerencial from './components/VistaGerencial.vue'
import VistaOperativa from './components/VistaOperativa.vue'
import { useMetricasDashboard } from './composables/useMetricasDashboard'
import { filtrosDesdeQuery, filtrosPorDefecto, queryDesdeFiltros, resumenFiltros, vistaDesdeQuery } from './filtros'
import type { FiltrosDashboard, Vista } from './types'

/**
 * Dashboard de Recruiting: métricas del área con filtros de período, área y seniority, en dos vistas (operativa y
 * gerencial) sobre la misma respuesta. Filtros y vista viven en la URL: se pueden compartir y se conservan al cambiar
 * de vista. La cuenta admin@admin.com no llega acá: Flask la lleva a su Manager Dashboard.
 */
const ruta = useRoute()
const router = useRouter()
const hoy = new Date()

const filtros = computed(() => filtrosDesdeQuery(ruta.query, hoy))
const vista = computed(() => vistaDesdeQuery(ruta.query))
const metricas = useMetricasDashboard(filtros)
const datos = computed(() => metricas.data.value)
const actualizando = computed(() => metricas.isFetching.value && metricas.isPlaceholderData.value)
const error = computed(() => (metricas.isError.value && !datos.value ? metricas.error.value : null))
const sinAcceso = computed(() => error.value !== null && 'estado' in error.value && error.value.estado === 403)

const cambiarFiltros = (nuevos: FiltrosDashboard) => void router.push({ query: queryDesdeFiltros(nuevos, vista.value) })
const restablecer = () => cambiarFiltros(filtrosPorDefecto(hoy))
const cambiarVista = (nueva: Vista) => void router.replace({ query: queryDesdeFiltros(filtros.value, nueva) })

const VISTAS: { valor: Vista; nombre: string; descripcion: string; icono: typeof BarChart3 }[] = [
  { valor: 'operativa', nombre: 'Vista operativa', descripcion: 'Seguimiento del equipo y del pipeline', icono: LayoutDashboard },
  { valor: 'gerencial', nombre: 'Vista gerencial', descripcion: 'Estado general del área', icono: Briefcase },
]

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
      <a
        href="/recruiting/dashboard/actividad"
        class="inline-flex items-center gap-2 rounded-xl border border-dark-200 bg-white px-4 py-2 text-sm font-medium text-dark-700 shadow-xs transition-colors hover:border-primary-300 hover:bg-primary-50/40"
        data-testid="enlace-actividad"
      >
        <Bell class="h-4 w-4" /> Actividad y avisos
      </a>
    </header>

    <BarraFiltros :filtros="filtros" :opciones="datos?.opciones" :hoy="hoy" @cambiar="cambiarFiltros" @restablecer="restablecer" />

    <div class="flex flex-wrap items-end justify-between gap-3 border-b border-dark-200">
      <div class="flex gap-1" role="tablist" aria-label="Vistas del dashboard">
        <button
          v-for="v in VISTAS"
          :key="v.valor"
          type="button"
          role="tab"
          :aria-selected="vista === v.valor"
          :title="v.descripcion"
          class="-mb-px inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm transition-colors"
          :class="
            vista === v.valor
              ? 'border-primary-600 font-bold text-primary-700'
              : 'border-transparent font-medium text-dark-500 hover:border-dark-300 hover:text-dark-700'
          "
          :data-testid="`pestana-${v.valor}`"
          @click="cambiarVista(v.valor)"
        >
          <component :is="v.icono" class="h-4 w-4" /> {{ v.nombre }}
        </button>
      </div>
      <p v-if="datos" class="pb-2 text-xs text-dark-500" data-testid="resumen-filtros">
        <span class="font-semibold text-dark-700">{{ resumenFiltros(datos.filtros.periodo.etiqueta, datos.filtros.area, datos.filtros.seniority) }}</span>
        · del {{ fechaCorta(datos.filtros.periodo.desde) }} al {{ fechaCorta(datos.filtros.periodo.hasta) }}
      </p>
    </div>

    <div v-if="sinAcceso" class="rounded-2xl border border-dark-200 bg-white px-6 py-12 text-center" data-testid="dashboard-sin-acceso">
      <p class="text-sm text-dark-600">{{ error?.message }}</p>
      <a href="/recruiting/dashboard" class="mt-3 inline-block text-sm font-medium text-primary-700 hover:underline">Ir a mi dashboard</a>
    </div>

    <div v-else-if="error" class="rounded-2xl border border-dark-200 bg-white px-6 py-12 text-center" data-testid="dashboard-error">
      <p class="mb-3 text-sm text-dark-600">{{ error.message }}</p>
      <Button label="Reintentar" size="small" @click="metricas.refetch()" />
    </div>

    <div v-else-if="!datos" class="grid grid-cols-[repeat(auto-fit,minmax(15rem,1fr))] gap-4" aria-busy="true" aria-label="Cargando métricas">
      <div v-for="n in 4" :key="n" class="h-36 animate-pulse rounded-2xl border border-dark-100 bg-white"></div>
    </div>

    <div
      v-else
      role="tabpanel"
      class="transition-opacity duration-200"
      :class="actualizando ? 'pointer-events-none opacity-60' : ''"
      :aria-busy="actualizando"
    >
      <VistaOperativa v-if="vista === 'operativa'" :datos="datos" />
      <VistaGerencial v-else :datos="datos" />

      <ul class="mt-6 space-y-1 text-xs text-dark-400" data-testid="dashboard-notas">
        <li v-for="nota in datos.notas" :key="nota">{{ nota }}</li>
      </ul>
    </div>
  </div>
</template>
