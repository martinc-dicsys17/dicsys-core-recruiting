<script setup lang="ts">
import { ArrowDown, Info, Table2, TrendingDown, TriangleAlert } from '@lucide/vue'
import Tooltip from 'primevue/tooltip'
import { computed, ref } from 'vue'

import { formatoNumero, formatoPorcentaje, plural } from '../filtros'
import { anchoBarra, COLOR_ETAPA, esMayorCaida, mensajeMayorCaida, textoTransicion } from '../presentacion'
import type { Embudo } from '../types'

/**
 * Embudo de conversión: barras horizontales sobre una misma base (una por etapa, en el orden del proceso), con la
 * cantidad y el % de los postulados al lado, y entre etapas la conversión y la pérdida. La transición con la mayor
 * caída se marca con ícono y texto. «Ver tabla» muestra los mismos números sin gráfico.
 */
const props = defineProps<{ embudo: Embudo; compacto?: boolean }>()

const vTooltip = Tooltip
const comoTabla = ref(false)
const maximo = computed(() => props.embudo.etapas[0]?.cantidad ?? 0)
const mayorCaida = computed(() => mensajeMayorCaida(props.embudo))
</script>

<template>
  <div data-testid="embudo">
    <p
      v-if="embudo.postulaciones === 0"
      class="rounded-xl bg-dark-50 px-4 py-6 text-center text-sm text-dark-500"
      data-testid="embudo-sin-datos"
    >
      Sin datos: no hay postulaciones iniciadas en el período.
    </p>

    <div
      v-else-if="!embudo.conversion_disponible"
      class="flex gap-3 rounded-xl border border-dark-200 bg-dark-50 p-4 text-sm text-dark-600"
      data-testid="embudo-no-disponible"
    >
      <TriangleAlert class="mt-0.5 h-4 w-4 shrink-0 text-dark-500" />
      <div>
        <p class="font-semibold text-dark-800">Conversión histórica no disponible</p>
        <p class="mt-1 leading-relaxed">{{ embudo.motivo_no_disponible }}</p>
      </div>
    </div>

    <template v-else>
      <div class="mb-3 flex justify-end">
        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-lg border border-dark-200 bg-white px-2.5 py-1 text-xs font-semibold text-dark-600 transition-colors hover:border-primary-200 hover:bg-primary-50 hover:text-primary-700"
          :aria-pressed="comoTabla"
          @click="comoTabla = !comoTabla"
        >
          <Table2 class="h-3.5 w-3.5" /> {{ comoTabla ? 'Ver gráfico' : 'Ver tabla' }}
        </button>
      </div>

      <table v-if="comoTabla" class="w-full text-left text-sm" data-testid="embudo-tabla">
        <thead class="border-b border-dark-200 text-xs text-dark-500">
          <tr>
            <th class="py-2 font-semibold">Etapa</th>
            <th class="py-2 text-right font-semibold">Postulaciones</th>
            <th class="py-2 text-right font-semibold">% de los postulados</th>
            <th class="py-2 text-right font-semibold">Conversión desde la anterior</th>
            <th class="py-2 text-right font-semibold">Pérdida desde la anterior</th>
          </tr>
        </thead>
        <tbody class="tabular-nums">
          <tr v-for="etapa in embudo.etapas" :key="etapa.clave" class="border-b border-dark-100">
            <td class="py-2 font-medium text-dark-800">{{ etapa.nombre }}</td>
            <td class="py-2 text-right">{{ formatoNumero(etapa.cantidad) }}</td>
            <td class="py-2 text-right">{{ formatoPorcentaje(etapa.porcentaje_del_inicio) }}</td>
            <td class="py-2 text-right">
              {{ etapa.perdidas_desde_anterior === null ? '—' : formatoPorcentaje(etapa.conversion_desde_anterior) }}
            </td>
            <td class="py-2 text-right">
              <template v-if="etapa.perdidas_desde_anterior === null">—</template>
              <template v-else>
                {{ formatoNumero(etapa.perdidas_desde_anterior) }} ({{ formatoPorcentaje(etapa.perdida_desde_anterior) }})
              </template>
            </td>
          </tr>
        </tbody>
      </table>

      <ol v-else class="space-y-1" aria-label="Embudo de conversión">
        <li v-for="etapa in embudo.etapas" :key="etapa.clave" :data-testid="`embudo-etapa-${etapa.clave}`">
          <!-- Transición desde la etapa anterior: conversión y pérdida -->
          <div
            v-if="textoTransicion(etapa)"
            class="my-1.5 ml-[11.75rem] flex flex-wrap items-center gap-2 text-xs"
            :class="esMayorCaida(embudo, etapa) ? 'font-semibold text-accent-orange-800' : 'text-dark-500'"
            :data-testid="`embudo-transicion-${etapa.clave}`"
          >
            <ArrowDown class="h-3.5 w-3.5 shrink-0" />
            <span>{{ textoTransicion(etapa) }}</span>
            <span
              v-if="esMayorCaida(embudo, etapa)"
              class="inline-flex items-center gap-1 rounded-full bg-accent-orange-50 px-2 py-0.5 text-[11px] font-bold text-accent-orange-800 ring-1 ring-accent-orange-100"
            >
              <TrendingDown class="h-3 w-3" /> Mayor caída
            </span>
          </div>

          <div class="grid grid-cols-[11rem_1fr] items-center gap-3">
            <span class="flex items-center gap-1.5 text-sm font-semibold text-dark-800">
              <span class="h-2.5 w-2.5 shrink-0 rounded-full" :style="{ backgroundColor: COLOR_ETAPA[etapa.clave] }" aria-hidden="true"></span>
              {{ etapa.nombre }}
              <span
                v-if="!compacto"
                v-tooltip.top="{ value: etapa.descripcion, class: 'max-w-xs text-xs' }"
                class="cursor-help text-dark-400 hover:text-dark-600"
                tabindex="0"
                :aria-label="etapa.descripcion"
              >
                <Info class="h-3.5 w-3.5" />
              </span>
            </span>
            <div class="flex min-w-0 items-center gap-3">
              <!-- el riel gris es el total de postulados; el tooltip va en el riel para que una etapa en 0 también lo tenga -->
              <div
                v-tooltip.top="{
                  value: `${etapa.nombre}: ${plural(etapa.cantidad, 'postulación', 'postulaciones')} (${formatoPorcentaje(etapa.porcentaje_del_inicio)} de los postulados)`,
                  class: 'text-xs',
                }"
                class="h-8 min-w-0 flex-1 overflow-hidden rounded-lg bg-dark-100 outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
                tabindex="0"
                role="img"
                :aria-label="`${etapa.nombre}: ${etapa.cantidad} postulaciones`"
              >
                <div
                  class="h-full rounded-lg transition-[width] duration-500"
                  :style="{ width: `${anchoBarra(etapa.cantidad, maximo)}%`, backgroundColor: COLOR_ETAPA[etapa.clave] }"
                ></div>
              </div>
              <span class="w-28 shrink-0 text-right text-sm text-dark-700">
                <strong class="text-base font-extrabold text-dark-900" :data-testid="`embudo-cantidad-${etapa.clave}`">{{ formatoNumero(etapa.cantidad) }}</strong>
                <span class="text-dark-500"> · {{ formatoPorcentaje(etapa.porcentaje_del_inicio) }}</span>
              </span>
            </div>
          </div>
          <!-- Desglose de las ofertas registradas: una oferta por postulación, la más reciente -->
          <p
            v-if="etapa.clave === 'ofertas' && etapa.cantidad > 0"
            class="mt-1.5 ml-[11.75rem] flex flex-wrap gap-x-3 gap-y-1 text-xs text-dark-600"
            data-testid="embudo-ofertas-desglose"
          >
            <span><strong class="text-amber-700">{{ embudo.ofertas_desglose.pendientes }}</strong> pendientes</span>
            <span><strong class="text-emerald-700">{{ embudo.ofertas_desglose.aceptadas }}</strong> aceptadas</span>
            <span><strong class="text-rose-700">{{ embudo.ofertas_desglose.rechazadas }}</strong> rechazadas</span>
          </p>
        </li>
      </ol>

      <dl class="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-3" data-testid="embudo-resumen">
        <div class="rounded-xl bg-dark-50 px-3 py-2.5">
          <dt class="text-xs font-semibold text-dark-500">Ingresos concretados</dt>
          <dd class="text-xl font-extrabold text-dark-900 tabular-nums" data-testid="embudo-resumen-ingresos">
            {{ formatoNumero(embudo.ingresos) }}
          </dd>
        </div>
        <div class="rounded-xl bg-dark-50 px-3 py-2.5">
          <dt class="text-xs font-semibold text-dark-500">Conversión total (postulados → ingresos)</dt>
          <dd class="text-xl font-extrabold text-dark-900 tabular-nums" data-testid="embudo-resumen-total">
            {{ formatoPorcentaje(embudo.conversion_total) }}
          </dd>
        </div>
        <div class="rounded-xl bg-dark-50 px-3 py-2.5">
          <dt class="text-xs font-semibold text-dark-500">Mayor pérdida</dt>
          <dd class="text-sm font-bold text-accent-orange-800" data-testid="embudo-resumen-caida">
            <template v-if="embudo.mayor_caida">{{ embudo.mayor_caida.desde }} → {{ embudo.mayor_caida.hasta }}</template>
            <template v-else>Sin pérdidas</template>
          </dd>
        </div>
      </dl>

      <p
        v-if="mayorCaida"
        class="mt-3 flex items-start gap-2 rounded-xl border-l-4 border-accent-orange bg-accent-orange-50 px-3 py-2.5 text-sm font-medium text-accent-orange-800"
        data-testid="embudo-mayor-caida"
      >
        <TrendingDown class="mt-0.5 h-4 w-4 shrink-0" /> {{ mayorCaida }}
      </p>

      <ul v-if="embudo.advertencias.length" class="mt-3 space-y-1.5" data-testid="embudo-advertencias">
        <li
          v-for="aviso in embudo.advertencias"
          :key="aviso"
          class="flex items-start gap-2 rounded-xl bg-dark-50 px-3 py-2 text-xs leading-relaxed text-dark-600"
        >
          <TriangleAlert class="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent-orange-800" /> {{ aviso }}
        </li>
      </ul>

      <p class="mt-3 text-xs text-dark-500" data-testid="embudo-nota-cohorte">
        El porcentaje de cada etapa se calcula sobre la etapa anterior; «pérdida» son las postulaciones que no avanzaron.
        Cada postulación (candidato + búsqueda) cuenta como un proceso, y las recientes pueden seguir avanzando: estos
        números pueden cambiar con el tiempo. Una oferta cuenta solo si fue registrada en el Pipeline; llegar a la etapa
        Oferta sin registrarla no la cuenta.
      </p>
    </template>

    <p
      v-if="embudo.conversion_disponible && embudo.postulaciones_sin_historial"
      class="mt-3 text-xs text-dark-500"
      data-testid="embudo-sin-historial"
    >
      {{ plural(embudo.postulaciones_sin_historial, 'postulación cambió', 'postulaciones cambiaron') }} de etapa sin
      historial registrado: no se sabe qué etapas alcanzaron y quedan fuera de la conversión (de
      {{ formatoNumero(embudo.postulaciones) }} iniciadas en el período).
    </p>
  </div>
</template>
