<script setup lang="ts">
import { computed } from 'vue'

import { formatoNumero } from '../filtros'
import { anchoBarra } from '../presentacion'

/**
 * Dónde están hoy las postulaciones del período (su etapa actual). Va en un azul claro, aparte de los colores del
 * embudo: no es lo que alcanzaron, y una postulación descartada figura en Descartados (en naranja, el color de las
 * pérdidas) aunque haya llegado lejos.
 */
const props = defineProps<{ distribucion: { etapa: string; cantidad: number }[] }>()

const maximo = computed(() => Math.max(0, ...props.distribucion.map((d) => d.cantidad)))
const esDescarte = (etapa: string) => etapa.toLowerCase().startsWith('descartad')
</script>

<template>
  <div data-testid="distribucion-actual">
    <p v-if="!distribucion.length" class="rounded-xl bg-dark-50 px-4 py-6 text-center text-sm text-dark-500">
      Sin datos: no hay postulaciones en el período.
    </p>
    <table v-else class="w-full text-sm">
      <caption class="sr-only">Etapa actual de las postulaciones del período</caption>
      <tbody>
        <tr v-for="fila in distribucion" :key="fila.etapa" :class="fila.cantidad ? '' : 'text-dark-400'">
          <th scope="row" class="w-40 py-1.5 pr-3 text-left text-xs font-medium" :class="fila.cantidad ? 'font-semibold text-dark-800' : ''">
            {{ fila.etapa }}
          </th>
          <td class="py-1.5">
            <div class="flex items-center gap-2">
              <div class="h-2.5 min-w-0 flex-1 overflow-hidden rounded-full bg-dark-100" aria-hidden="true">
                <div
                  class="h-full rounded-full"
                  :class="esDescarte(fila.etapa) ? 'bg-accent-orange' : 'bg-primary-300'"
                  :style="{ width: `${anchoBarra(fila.cantidad, maximo)}%` }"
                ></div>
              </div>
              <span class="w-8 shrink-0 text-right text-xs tabular-nums" :class="fila.cantidad ? 'font-bold text-dark-900' : ''">
                {{ formatoNumero(fila.cantidad) }}
              </span>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
