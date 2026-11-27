<script setup lang="ts">
import { Info, PauseCircle } from '@lucide/vue'
import { computed } from 'vue'

import { formatoNumero, formatoPorcentaje } from '../filtros'
import { COLOR } from '../paleta'
import { anchoBarra } from '../presentacion'
import type { Cancelacion } from '../types'
import PanelSeccion from './PanelSeccion.vue'

/**
 * Tasa de cancelación de búsquedas: la tasa, una barra con la proporción de canceladas y suspendidas sobre las abiertas
 * del período y los tres números. Lo usan los dos dashboards (Recruiting y Manager).
 */
const props = defineProps<{ cancelacion: Cancelacion }>()

const c = computed(() => props.cancelacion)
const segmentos = computed(() => [
  { nombre: 'Canceladas', cantidad: c.value.canceladas, color: COLOR.naranjaOscuro, testId: 'cancelacion-canceladas' },
  { nombre: 'Suspendidas', cantidad: c.value.suspendidas, color: COLOR.naranja, testId: 'cancelacion-suspendidas' },
])
</script>

<template>
  <PanelSeccion
    titulo="Tasa de cancelación de búsquedas"
    subtitulo="Búsquedas abiertas en el período que hoy están canceladas o suspendidas"
    :icono="PauseCircle"
    tono="naranja"
    :ayuda="c.criterio"
    test-id="panel-cancelacion"
  >
    <!-- la tasa y los tres números en una fila; abajo, la barra con la proporción sobre las abiertas del período -->
    <dl class="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <div class="rounded-xl border border-accent-orange-100 bg-accent-orange-50 px-4 py-3">
        <dt class="text-xs font-semibold text-accent-orange-800">Tasa</dt>
        <dd class="mt-1 text-3xl font-extrabold tracking-tight text-accent-orange-800 tabular-nums" data-testid="cancelacion-tasa">
          {{ formatoPorcentaje(c.tasa) }}
        </dd>
      </div>
      <div class="rounded-xl border border-dark-100 bg-dark-50 px-4 py-3">
        <dt class="flex items-center gap-2 text-xs font-semibold text-dark-600">
          <span class="h-2.5 w-2.5 rounded-full bg-dark-300" aria-hidden="true"></span> Abiertas en el período
        </dt>
        <dd class="mt-1 text-3xl font-bold text-dark-900 tabular-nums" data-testid="cancelacion-abiertas">
          {{ formatoNumero(c.busquedas_abiertas) }}
        </dd>
      </div>
      <div v-for="s in segmentos" :key="s.nombre" class="rounded-xl border border-dark-100 bg-dark-50 px-4 py-3">
        <dt class="flex items-center gap-2 text-xs font-semibold text-dark-600">
          <span class="h-2.5 w-2.5 rounded-full" :style="{ backgroundColor: s.color }" aria-hidden="true"></span>
          {{ s.nombre }}
        </dt>
        <dd class="mt-1 text-3xl font-bold text-dark-900 tabular-nums" :data-testid="s.testId">{{ formatoNumero(s.cantidad) }}</dd>
      </div>
    </dl>

    <div
      class="mt-4 flex h-3 gap-0.5 overflow-hidden rounded-full bg-dark-100"
      role="img"
      :aria-label="`${c.canceladas} canceladas y ${c.suspendidas} suspendidas de ${c.busquedas_abiertas} abiertas`"
    >
      <template v-for="s in segmentos" :key="s.nombre">
        <div
          v-if="s.cantidad"
          class="h-full"
          :style="{ width: `${anchoBarra(s.cantidad, c.busquedas_abiertas)}%`, backgroundColor: s.color }"
        ></div>
      </template>
    </div>

    <p
      class="mt-4 rounded-xl border-l-4 border-primary-300 bg-primary-50 px-3 py-2 text-sm text-primary-900"
      data-testid="cancelacion-nota-externos"
    >
      Una cancelación o pausa no necesariamente representa un fallo de Recruiting. Muchas veces responde a decisiones de
      otras áreas, como cambios de presupuesto o prioridades del negocio.
    </p>
    <p class="mt-2 flex gap-1.5 text-xs text-dark-500" data-testid="cancelacion-limitacion">
      <Info class="mt-0.5 h-3.5 w-3.5 shrink-0" /> {{ c.limitacion }}
    </p>
  </PanelSeccion>
</template>
