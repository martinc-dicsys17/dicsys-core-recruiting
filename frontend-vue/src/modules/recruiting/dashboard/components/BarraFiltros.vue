<script setup lang="ts">
import { CalendarRange, RotateCcw } from '@lucide/vue'
import Button from 'primevue/button'
import Select from 'primevue/select'
import { computed, onBeforeUnmount } from 'vue'

import {
  hayFiltrosElegidos,
  OPCIONES_AGRUPACION,
  permiteAgrupar,
  opcionesAnio,
  opcionesArea,
  opcionesParte,
  parteDesdeValor,
  TODOS_LOS_ANIOS,
  TODOS_LOS_MESES,
  valorParte,
  type ValorParte,
} from '../filtros'
import type { Agrupacion, FiltrosDashboard } from '../types'

/**
 * Filtros generales del dashboard, en una fila sobre las dos vistas: período (mes o trimestre, y año, cada uno con su
 * opción «Todos»), área y seniority. Los 12 meses y los trimestres se ofrecen siempre; los años salen de los datos, las
 * áreas de los departamentos de Nómina y las seniorities del catálogo de niveles (los manda el backend).
 */
const props = defineProps<{
  filtros: FiltrosDashboard
  opciones: { areas: string[]; seniorities: string[]; anios: number[] } | undefined
  hoy: Date
  /** Solo la vista Gerencial tiene evoluciones que agrupar. */
  conAgrupacion?: boolean
}>()
const emit = defineEmits<{ cambiar: [filtros: FiltrosDashboard]; restablecer: [] }>()

interface Opcion<T> {
  valor: T
  etiqueta: string
}

const partes = opcionesParte()
const anios = computed(() => opcionesAnio(props.opciones?.anios ?? [], props.filtros.anio, props.hoy))

/** Las opciones del backend, más la elegida si no está (por ejemplo, un enlace compartido con un área sin búsquedas). */
function conTodos(valores: string[] | undefined, elegido: string, todos: string): Opcion<string>[] {
  const lista = [...(valores ?? [])]
  if (elegido && !lista.includes(elegido)) lista.unshift(elegido)
  return [{ valor: '', etiqueta: todos }, ...lista.map((v) => ({ valor: v, etiqueta: v }))]
}
const areas = computed(() => opcionesArea(props.opciones?.areas ?? [], props.filtros.area))
const seniorities = computed(() => conTodos(props.opciones?.seniorities, props.filtros.seniority, 'Todos los seniorities'))
const hayFiltros = computed(() => hayFiltrosElegidos(props.filtros, props.hoy))

const mostrarAgrupacion = computed(() => props.conAgrupacion && permiteAgrupar(props.filtros))

const cambiar = (parcial: Partial<FiltrosDashboard>) => emit('cambiar', { ...props.filtros, ...parcial })

// Con un combo abierto la página queda fija: se bloquea el scroll del documento (compensando el ancho de la barra para
// que el contenido no se corra) y se libera al cerrarlo
function fijarPagina(fijar: boolean): void {
  const html = document.documentElement
  html.style.paddingRight = fijar ? `${window.innerWidth - html.clientWidth}px` : ''
  html.style.overflow = fijar ? 'hidden' : ''
}
onBeforeUnmount(() => fijarPagina(false))

// '' o null (todas / todos) PrimeVue lo trata como vacío y muestra el placeholder, que repite el texto de esa opción
const ESTILO_SELECT = 'bg-white!'
</script>

<template>
  <section
    class="rounded-2xl border border-dark-100 bg-white p-4 shadow-soft"
    aria-labelledby="titulo-filtros"
    data-testid="dashboard-filtros"
  >
    <div class="-mt-1 mb-2 flex items-center justify-between gap-3">
      <h2 id="titulo-filtros" class="text-sm font-semibold text-dark-800">Filtros</h2>
      <Button
        label="Restablecer"
        severity="secondary"
        text
        size="small"
        :disabled="!hayFiltros"
        data-testid="filtros-restablecer"
        @click="emit('restablecer')"
      >
        <template #icon><RotateCcw class="mr-1.5 h-4 w-4" /></template>
      </Button>
    </div>

    <div class="flex flex-wrap items-end gap-x-4 gap-y-3">
      <div class="flex flex-col gap-1.5">
        <span class="flex items-center gap-1.5 text-xs font-semibold text-dark-600">
          <CalendarRange class="h-3.5 w-3.5" /> Período
        </span>
        <div class="flex flex-wrap items-center gap-2">
          <Select
            :model-value="valorParte(filtros)"
            :options="partes"
            option-label="etiqueta"
            option-value="valor"
            option-group-label="grupo"
            option-group-children="opciones"
            :class="[ESTILO_SELECT, 'w-52']"
            :placeholder="TODOS_LOS_MESES"
            scroll-height="24rem"
            aria-label="Mes o trimestre"
            data-testid="filtro-mes"
            @before-show="fijarPagina(true)"
            @hide="fijarPagina(false)"
            @update:model-value="(valor: ValorParte) => cambiar(parteDesdeValor(valor))"
          />
          <Select
            :model-value="filtros.anio"
            :options="anios"
            option-label="etiqueta"
            option-value="valor"
            :class="[ESTILO_SELECT, 'w-48']"
            :placeholder="TODOS_LOS_ANIOS"
            aria-label="Año"
            data-testid="filtro-anio"
            @before-show="fijarPagina(true)"
            @hide="fijarPagina(false)"
            @update:model-value="(anio: number | null) => cambiar({ anio })"
          />
        </div>
      </div>

      <div class="flex min-w-48 flex-1 flex-col gap-1.5">
        <span class="text-xs font-semibold text-dark-600">Área</span>
        <Select
          :model-value="areas.valor"
          :options="areas.opciones"
          option-label="etiqueta"
          option-value="valor"
          :class="ESTILO_SELECT"
          placeholder="Todas las áreas"
          aria-label="Área"
          data-testid="filtro-area"
          @before-show="fijarPagina(true)"
          @hide="fijarPagina(false)"
          @update:model-value="(area: string) => cambiar({ area })"
        />
      </div>

      <div class="flex min-w-52 flex-1 flex-col gap-1.5">
        <span class="text-xs font-semibold text-dark-600">Seniority</span>
        <Select
          :model-value="filtros.seniority"
          :options="seniorities"
          option-label="etiqueta"
          option-value="valor"
          :class="ESTILO_SELECT"
          placeholder="Todos los seniorities"
          aria-label="Seniority"
          data-testid="filtro-seniority"
          @before-show="fijarPagina(true)"
          @hide="fijarPagina(false)"
          @update:model-value="(seniority: string) => cambiar({ seniority })"
        />
      </div>

      <div v-if="mostrarAgrupacion" class="flex min-w-44 flex-col gap-1.5">
        <span class="text-xs font-semibold text-dark-600">Evolución por</span>
        <Select
          :model-value="filtros.agrupacion"
          :options="OPCIONES_AGRUPACION"
          option-label="etiqueta"
          option-value="valor"
          :class="ESTILO_SELECT"
          aria-label="Agrupación de las evoluciones"
          data-testid="filtro-agrupacion"
          @before-show="fijarPagina(true)"
          @hide="fijarPagina(false)"
          @update:model-value="(agrupacion: Agrupacion) => cambiar({ agrupacion })"
        />
      </div>
    </div>
  </section>
</template>
