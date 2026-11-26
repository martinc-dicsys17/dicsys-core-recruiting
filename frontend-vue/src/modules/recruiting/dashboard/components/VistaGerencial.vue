<script setup lang="ts">
import { Clock, Handshake, Info, PauseCircle } from '@lucide/vue'
import { computed } from 'vue'

import { formatoDias, formatoNumero, formatoPorcentaje } from '../filtros'
import { detalleCancelacion, detalleCierre, puntosCierre, puntosPostulaciones } from '../presentacion'
import type { MetricasDashboard } from '../types'
import AyudaMetrica from './AyudaMetrica.vue'
import EmbudoConversion from './EmbudoConversion.vue'
import GraficoMensual from './GraficoMensual.vue'
import TarjetaIndicador from './TarjetaIndicador.vue'

/**
 * Vista gerencial: el estado del área de un vistazo con las mismas métricas y criterios que la operativa (misma
 * respuesta del backend): indicadores principales, embudo general con su mayor caída y la evolución mensual.
 */
const props = defineProps<{ datos: MetricasDashboard }>()

const cierre = computed(() => props.datos.tiempo_cierre)
const ofertas = computed(() => props.datos.aceptacion_ofertas)
const cancelacion = computed(() => props.datos.cancelacion)
const variosMeses = computed(() => cierre.value.evolucion.length > 1)
const formatoDiasCorto = (v: number) => formatoDias(v).replace(' días', ' d').replace(' día', ' d')

const TARJETA = 'rounded-2xl border border-dark-200 bg-white p-6 shadow-xs'
</script>

<template>
  <div class="space-y-6" data-testid="vista-gerencial">
    <div class="grid grid-cols-[repeat(auto-fit,minmax(16rem,1fr))] gap-4">
      <TarjetaIndicador
        titulo="Tiempo promedio de cierre"
        :icono="Clock"
        :valor="cierre.promedio_dias === null ? null : formatoDias(cierre.promedio_dias)"
        :detalle="detalleCierre(datos)"
        :ayuda="cierre.criterio"
        test-id="gerencial-cierre"
      />
      <TarjetaIndicador
        titulo="Tasa de aceptación de ofertas"
        :icono="Handshake"
        :valor="ofertas.tasa === null ? null : formatoPorcentaje(ofertas.tasa)"
        :ayuda="ofertas.criterio"
        :no-disponible="!ofertas.disponible"
        motivo="El sistema no registra las ofertas ni su resultado: no hay datos para calcularla."
        test-id="gerencial-ofertas"
      />
      <TarjetaIndicador
        titulo="Tasa de cancelación de búsquedas"
        :icono="PauseCircle"
        :valor="cancelacion.tasa === null ? null : formatoPorcentaje(cancelacion.tasa)"
        :detalle="detalleCancelacion(datos)"
        :ayuda="`${cancelacion.criterio} ${cancelacion.limitacion}`"
        test-id="gerencial-cancelacion"
      />
    </div>

    <section :class="TARJETA" aria-labelledby="titulo-embudo-general" data-testid="gerencial-embudo">
      <header class="mb-4 flex items-start justify-between gap-4">
        <div>
          <h2 id="titulo-embudo-general" class="text-lg font-semibold text-dark-900">Embudo general de Recruiting</h2>
          <p class="text-sm text-dark-500">
            {{ formatoNumero(datos.embudo.postulaciones) }}
            {{ datos.embudo.postulaciones === 1 ? 'postulación iniciada' : 'postulaciones iniciadas' }} en el período y
            hasta dónde llegaron
          </p>
        </div>
        <AyudaMetrica :texto="datos.embudo.criterio" titulo="Embudo general de Recruiting" />
      </header>
      <EmbudoConversion :embudo="datos.embudo" compacto />
    </section>

    <section :class="TARJETA" aria-labelledby="titulo-evolucion" data-testid="gerencial-evolucion">
      <header class="mb-4">
        <h2 id="titulo-evolucion" class="text-lg font-semibold text-dark-900">Evolución</h2>
        <p class="text-sm text-dark-500">Mes a mes dentro del período elegido</p>
      </header>
      <p v-if="!variosMeses" class="rounded-xl bg-dark-50 px-4 py-6 text-center text-sm text-dark-500">
        El período elegido es un mes: la evolución se ve al elegir Trimestre o Año.
      </p>
      <div v-else class="grid grid-cols-[repeat(auto-fit,minmax(22rem,1fr))] gap-8">
        <div>
          <h3 class="text-sm font-semibold text-dark-800">Tiempo promedio de cierre por mes</h3>
          <p class="mb-2 text-xs text-dark-500">Días promedio de las búsquedas cerradas en cada mes</p>
          <GraficoMensual
            :puntos="puntosCierre(datos)"
            :formato="formatoDiasCorto"
            nombre-valor="Promedio de días"
            :hay-datos="cierre.busquedas_cerradas > 0"
            vacio="Sin datos: ninguna búsqueda se cerró con éxito en el período."
            test-id="gerencial-grafico-cierre"
          />
        </div>
        <div>
          <h3 class="text-sm font-semibold text-dark-800">Postulaciones por mes</h3>
          <p class="mb-2 text-xs text-dark-500">Iniciadas en cada mes; el detalle muestra hasta dónde llegaron</p>
          <GraficoMensual
            v-if="datos.embudo.conversion_disponible"
            :puntos="puntosPostulaciones(datos)"
            :formato="formatoNumero"
            nombre-valor="Postulaciones"
            :hay-datos="datos.embudo.postulaciones > 0"
            vacio="Sin datos: no hay postulaciones iniciadas en el período."
            test-id="gerencial-grafico-postulaciones"
          />
          <p v-else class="text-sm text-dark-500">{{ datos.embudo.motivo_no_disponible }}</p>
        </div>
      </div>
      <p class="mt-4 flex gap-1.5 text-xs text-dark-500">
        <Info class="mt-0.5 h-3.5 w-3.5 shrink-0" />
        La cancelación no tiene evolución mensual: el sistema no guarda cuándo se canceló o suspendió cada búsqueda. La
        aceptación de ofertas no se registra.
      </p>
    </section>
  </div>
</template>
