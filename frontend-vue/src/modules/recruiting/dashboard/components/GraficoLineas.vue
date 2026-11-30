<script setup lang="ts">
import { Table2 } from '@lucide/vue'
import { computed, ref } from 'vue'

import { etiquetaMes, etiquetasEje, SIN_DATOS } from '../filtros'
import type { SerieLinea } from '../types'

/**
 * Gráfico de líneas por mes en SVG (sin dependencias): una o varias series. Un mes sin datos (null) corta la línea y
 * queda marcado «s/d», que no es un cero. Cada punto muestra su valor al pasar el mouse; «Ver tabla» muestra los mismos
 * números. Si el período no tiene registros (`hayDatos`), se muestra `vacio`.
 */
const props = defineProps<{
  meses: string[]
  series: SerieLinea[]
  formato: (valor: number) => string
  hayDatos: boolean
  vacio: string
  testId: string
  /** Tope del eje (por ejemplo 100 para porcentajes); sin él, el máximo de los datos. */
  maximo?: number
}>()

const ANCHO = 640
const ALTO = 200
const MARGEN = { izquierda: 8, derecha: 8, arriba: 14, abajo: 8 }

const comoTabla = ref(false)
const tope = computed(() => {
  const valores = props.series.flatMap((s) => s.valores.filter((v): v is number => v !== null))
  return props.maximo ?? Math.max(1, ...valores)
})
const x = (i: number) =>
  props.meses.length <= 1
    ? ANCHO / 2
    : MARGEN.izquierda + (i * (ANCHO - MARGEN.izquierda - MARGEN.derecha)) / (props.meses.length - 1)
const y = (valor: number) => MARGEN.arriba + (1 - valor / tope.value) * (ALTO - MARGEN.arriba - MARGEN.abajo)

/** Tramos continuos de cada serie (un null corta la línea). */
function tramos(valores: (number | null)[]): string[] {
  const resultado: string[] = []
  let actual: string[] = []
  valores.forEach((v, i) => {
    if (v === null) {
      if (actual.length) resultado.push(actual.join(' '))
      actual = []
    } else actual.push(`${x(i)},${y(v)}`)
  })
  if (actual.length) resultado.push(actual.join(' '))
  return resultado
}

const eje = computed(() => etiquetasEje(props.meses))
const guias = computed(() => [0, 0.5, 1].map((f) => ({ y: y(tope.value * f), etiqueta: props.formato(tope.value * f) })))
const valorTexto = (v: number | null) => (v === null ? SIN_DATOS : props.formato(v))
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
            <span class="relative h-[3px] w-5 rounded" :style="{ backgroundColor: s.color }">
              <span class="absolute top-1/2 left-1/2 h-2 w-2 -translate-1/2 rounded-full" :style="{ backgroundColor: s.color }"></span>
            </span>
            {{ s.nombre }}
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
            <td v-for="s in series" :key="s.nombre" class="py-2 text-right">{{ valorTexto(s.valores[i] ?? null) }}</td>
          </tr>
        </tbody>
      </table>

      <div v-else class="flex gap-2">
        <div class="flex h-48 w-14 shrink-0 flex-col justify-between text-right text-[11px] text-dark-400" aria-hidden="true">
          <span v-for="g in [...guias].reverse()" :key="g.y">{{ g.etiqueta }}</span>
        </div>
        <div class="min-w-0 flex-1">
          <svg :viewBox="`0 0 ${ANCHO} ${ALTO}`" preserveAspectRatio="none" class="h-48 w-full overflow-visible" role="img" :aria-label="series.map((s) => s.nombre).join(', ')">
            <line v-for="g in guias" :key="g.y" :x1="0" :x2="ANCHO" :y1="g.y" :y2="g.y" stroke="#e2e8f0" stroke-dasharray="4 4" stroke-width="1" vector-effect="non-scaling-stroke" />
            <g v-for="s in series" :key="s.nombre">
              <polyline
                v-for="(puntos, t) in tramos(s.valores)"
                :key="t"
                :points="puntos"
                fill="none"
                :stroke="s.color"
                stroke-width="2.5"
                stroke-linejoin="round"
                vector-effect="non-scaling-stroke"
              />
              <template v-for="(v, i) in s.valores" :key="i">
                <circle v-if="v !== null" :cx="x(i)" :cy="y(v)" r="4.5" :fill="s.color" stroke="#fff" stroke-width="2" vector-effect="non-scaling-stroke">
                  <title>{{ etiquetaMes(meses[i] ?? '', true) }} · {{ s.nombre }}: {{ formato(v) }}</title>
                </circle>
              </template>
            </g>
          </svg>
          <div class="mt-1.5 flex justify-between gap-1" aria-hidden="true">
            <span
              v-for="(mes, i) in meses"
              :key="mes"
              class="min-w-0 flex-1 text-center text-xs text-dark-500"
              :class="meses.length > 12 ? 'overflow-visible whitespace-nowrap' : 'truncate'"
            >
              {{ eje[i] }}
            </span>
          </div>
          <p v-if="series.some((s) => s.valores.some((v) => v === null))" class="mt-2 text-[11px] text-dark-400">
            Un corte en la línea es un período sin datos (no es cero).
          </p>
        </div>
      </div>
    </template>
  </div>
</template>
