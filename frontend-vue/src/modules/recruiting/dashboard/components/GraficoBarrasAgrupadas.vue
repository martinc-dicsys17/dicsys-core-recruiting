<script setup lang="ts">
import { Table2 } from '@lucide/vue'
import Tooltip from 'primevue/tooltip'
import { computed, ref } from 'vue'

import { etiquetaMes, etiquetasEje, formatoNumero } from '../filtros'

/**
 * Columnas agrupadas por mes (HTML/CSS, como GraficoMensual): una columna por serie dentro de cada mes. Cada grupo
 * muestra su detalle al pasar el mouse; «Ver tabla» muestra los mismos números. Si el período no tiene registros
 * (`hayDatos`), se muestra `vacio`.
 */
const props = defineProps<{
  meses: string[]
  series: { nombre: string; color: string; valores: number[] }[]
  hayDatos: boolean
  vacio: string
  testId: string
}>()

const vTooltip = Tooltip
const comoTabla = ref(false)
const maximo = computed(() => Math.max(1, ...props.series.flatMap((s) => s.valores)))
const alto = (valor: number) => (valor > 0 ? Math.max(2, (valor / maximo.value) * 88) : 0)
const eje = computed(() => etiquetasEje(props.meses))
// con pocos meses, cada columna lleva su número arriba (con muchos, el detalle está al pasar el mouse y en la tabla)
const rotular = computed(() => props.meses.length <= 3)
const detalle = (i: number) =>
  [etiquetaMes(props.meses[i] ?? '', true), ...props.series.map((s) => `${s.nombre}: ${formatoNumero(s.valores[i] ?? 0)}`)].join('\n')
</script>

<template>
  <div :data-testid="testId">
    <p v-if="!hayDatos" class="flex min-h-56 items-center justify-center rounded-xl border border-dashed border-dark-200 bg-dark-50/70 px-4 py-6 text-center text-sm text-dark-500" :data-testid="`${testId}-vacio`">
      {{ vacio }}
    </p>
    <template v-else>
      <div class="mb-2 flex flex-wrap items-center justify-between gap-3">
        <ul class="flex flex-wrap gap-x-4 gap-y-1.5 text-xs font-medium text-dark-700" aria-label="Series">
          <li v-for="s in series" :key="s.nombre" class="inline-flex items-center gap-1.5">
            <span class="h-3 w-3 rounded-[3px]" :style="{ backgroundColor: s.color }"></span> {{ s.nombre }}
          </li>
        </ul>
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
            <th v-for="s in series" :key="s.nombre" class="py-2 text-right font-semibold">{{ s.nombre }}</th>
          </tr>
        </thead>
        <tbody class="tabular-nums">
          <tr v-for="(mes, i) in meses" :key="mes" class="border-b border-dark-100">
            <td class="py-2 text-dark-800">{{ etiquetaMes(mes, true) }}</td>
            <td v-for="s in series" :key="s.nombre" class="py-2 text-right">{{ formatoNumero(s.valores[i] ?? 0) }}</td>
          </tr>
        </tbody>
      </table>

      <div v-else role="group" :aria-label="series.map((s) => s.nombre).join(', ')">
        <div
          class="flex h-52 items-end gap-2 border-b border-dark-300 bg-[linear-gradient(to_top,var(--color-dark-100)_1px,transparent_1px)] bg-size-[100%_25%] px-1"
        >
          <div
            v-for="(mes, i) in meses"
            :key="mes"
            v-tooltip.top="{ value: detalle(i), class: 'text-xs whitespace-pre-line' }"
            class="flex h-full min-w-0 flex-1 cursor-default items-end justify-center gap-0.5 rounded-t-md outline-none hover:bg-dark-100/60 focus-visible:bg-primary-50"
            tabindex="0"
            :aria-label="detalle(i).replace(/\n/g, '. ')"
          >
            <div
              v-for="s in series"
              :key="s.nombre"
              class="flex h-full w-full flex-col items-center justify-end"
              :class="rotular ? 'max-w-12' : 'max-w-5'"
            >
              <span v-if="rotular" class="mb-1 text-xs font-bold text-dark-800 tabular-nums">{{ formatoNumero(s.valores[i] ?? 0) }}</span>
              <div
                class="w-full rounded-t-[4px] transition-[height] duration-500"
                :style="{ height: `${alto(s.valores[i] ?? 0)}%`, backgroundColor: s.color }"
              ></div>
            </div>
          </div>
        </div>
        <div class="mt-1.5 flex gap-2 px-1" aria-hidden="true">
          <span
            v-for="(mes, i) in meses"
            :key="mes"
            class="min-w-0 flex-1 text-xs text-dark-500"
            :class="meses.length > 12 ? 'overflow-visible text-left whitespace-nowrap' : 'truncate text-center'"
          >
            {{ eje[i] }}
          </span>
        </div>
      </div>
    </template>
  </div>
</template>
