<script setup lang="ts">
import { Table2 } from '@lucide/vue'
import Tooltip from 'primevue/tooltip'
import { computed, ref } from 'vue'

import { etiquetaMes, etiquetasEje, SIN_DATOS } from '../filtros'
import { COLOR_SERIE } from '../presentacion'
import type { PuntoMensual } from '../types'

/**
 * Columnas por mes de una sola serie. Cada columna muestra su detalle al pasar el mouse o con el foco; el valor se
 * rotula sobre la columna cuando son pocas (si no, solo el máximo). Un cero se rotula sin barra y un mes sin datos queda
 * marcado como «s/d», que no es un cero. Si el período no tiene registros (`hayDatos`), se muestra `vacio`. «Ver tabla»
 * muestra los mismos números.
 */
const props = defineProps<{
  puntos: PuntoMensual[]
  formato: (valor: number) => string
  /** Encabezado de la columna de valores en la tabla. */
  nombreValor: string
  /** Si el período tiene registros para graficar (búsquedas cerradas, postulaciones). Un promedio de 0 días es un dato. */
  hayDatos: boolean
  /** Texto cuando el período no tiene registros. */
  vacio: string
  testId: string
  /** Color de la serie (paleta.ts); por defecto, el azul de marca. */
  color?: string
}>()

const vTooltip = Tooltip
const comoTabla = ref(false)
const maximo = computed(() => Math.max(0, ...props.puntos.map((p) => p.valor ?? 0)))
const rotular = (p: PuntoMensual) => p.valor !== null && (props.puntos.length <= 4 || p.valor === maximo.value)
// con todos los años puede haber muchos meses: el eje rotula solo algunos (ver etiquetasEje)
const eje = computed(() => etiquetasEje(props.puntos.map((p) => p.mes)))
const ejeEspaciado = computed(() => props.puntos.length > 12)
const alto = (valor: number) => (maximo.value > 0 ? Math.max(2, (valor / maximo.value) * 82) : 2)
const relleno = computed(() => props.color ?? COLOR_SERIE)
</script>

<template>
  <div :data-testid="testId">
    <p
      v-if="!hayDatos"
      class="flex min-h-56 items-center justify-center rounded-xl border border-dashed border-dark-200 bg-dark-50/70 px-4 py-6 text-center text-sm text-dark-500"
      :data-testid="`${testId}-vacio`"
    >
      {{ vacio }}
    </p>
    <template v-else>
      <div class="mb-2 flex justify-end">
        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-lg border border-dark-200 bg-white px-2.5 py-1 text-xs font-semibold text-dark-600 transition-colors hover:border-primary-200 hover:bg-primary-50 hover:text-primary-700"
          :aria-pressed="comoTabla"
          @click="comoTabla = !comoTabla"
        >
          <Table2 class="h-3.5 w-3.5" /> {{ comoTabla ? 'Ver gráfico' : 'Ver tabla' }}
        </button>
      </div>

      <table v-if="comoTabla" class="w-full text-left text-sm" :data-testid="`${testId}-tabla`">
        <thead class="border-b border-dark-200 text-xs text-dark-500">
          <tr>
            <th class="py-2 font-semibold">Mes</th>
            <th class="py-2 text-right font-semibold">{{ nombreValor }}</th>
            <th class="py-2 pl-4 font-semibold">Detalle</th>
          </tr>
        </thead>
        <tbody class="tabular-nums">
          <tr v-for="p in puntos" :key="p.mes" class="border-b border-dark-100">
            <td class="py-2 text-dark-800">{{ etiquetaMes(p.mes, true) }}</td>
            <td class="py-2 text-right font-semibold">{{ p.valor === null ? SIN_DATOS : formato(p.valor) }}</td>
            <td class="py-2 pl-4 text-xs text-dark-500">{{ p.detalle.slice(1).join(' · ') }}</td>
          </tr>
        </tbody>
      </table>

      <div v-else role="group" :aria-label="nombreValor">
        <div
          class="flex h-48 items-end gap-2 border-b border-dark-300 bg-[linear-gradient(to_top,var(--color-dark-100)_1px,transparent_1px)] bg-size-[100%_25%] px-1"
        >
          <div
            v-for="p in puntos"
            :key="p.mes"
            v-tooltip.top="{ value: p.detalle.join('\n'), class: 'text-xs whitespace-pre-line' }"
            class="group flex h-full min-w-0 flex-1 cursor-default flex-col items-center justify-end rounded-t-md outline-none hover:bg-dark-100/60 focus-visible:bg-primary-50"
            tabindex="0"
            :aria-label="p.detalle.join('. ')"
          >
            <span v-if="p.valor === 0" class="mb-1 text-[11px] text-dark-400">{{ formato(0) }}</span>
            <template v-else-if="p.valor !== null">
              <span v-if="rotular(p)" class="mb-1 text-xs font-bold whitespace-nowrap text-dark-800">{{ formato(p.valor) }}</span>
              <div
                class="w-full max-w-12 rounded-t-[4px] transition-[height] duration-500 group-hover:opacity-85"
                :style="{ height: `${alto(p.valor)}%`, backgroundColor: relleno }"
              ></div>
            </template>
            <span v-else class="mb-1 text-[11px] text-dark-400">s/d</span>
          </div>
        </div>
        <div class="mt-1.5 flex gap-2 px-1" aria-hidden="true">
          <span
            v-for="(p, i) in puntos"
            :key="p.mes"
            class="min-w-0 flex-1 text-xs text-dark-500"
            :class="ejeEspaciado ? 'overflow-visible text-left whitespace-nowrap' : 'truncate text-center'"
          >
            {{ eje[i] }}
          </span>
        </div>
        <p v-if="puntos.some((p) => p.valor === null)" class="mt-2 text-[11px] text-dark-400">
          s/d: sin datos en ese período (no es cero).
        </p>
      </div>
    </template>
  </div>
</template>
