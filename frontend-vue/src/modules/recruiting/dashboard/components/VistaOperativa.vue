<script setup lang="ts">
import { BarChart3, Clock, Handshake, Info, PauseCircle, Timer, Users } from '@lucide/vue'
import { computed } from 'vue'

import { formatoDias, formatoNumero, formatoPorcentaje } from '../filtros'
import {
  detalleCancelacion,
  detalleCierre,
  detallePostulaciones,
  notasCierre,
  puntosCierre,
  seriesPostulacionesPorEtapa,
} from '../presentacion'
import { COLOR } from '../paleta'
import type { MetricasDashboard } from '../types'
import GraficoBarrasAgrupadas from './GraficoBarrasAgrupadas.vue'
import GraficoMensual from './GraficoMensual.vue'
import PanelCancelacion from './PanelCancelacion.vue'
import PanelEmbudo from './PanelEmbudo.vue'
import PanelSeccion from './PanelSeccion.vue'
import TarjetaIndicador from './TarjetaIndicador.vue'

/**
 * Dashboard de Recruiting (panel operativo): los cuatro indicadores arriba, el embudo con dónde están hoy las
 * postulaciones, el tiempo de cierre y la cancelación, y las postulaciones por mes cuando el período abarca varios meses.
 */
const props = defineProps<{ datos: MetricasDashboard }>()

const cierre = computed(() => props.datos.tiempo_cierre)
const embudo = computed(() => props.datos.embudo)
const ofertas = computed(() => props.datos.aceptacion_ofertas)
const cancelacion = computed(() => props.datos.cancelacion)
const variosMeses = computed(() => cierre.value.evolucion.length > 1)
const postulacionesPorMes = computed(() => seriesPostulacionesPorEtapa(props.datos))
const notas = computed(() => notasCierre(props.datos))
const diasRedondeados = computed(() => (cierre.value.promedio_dias === null ? null : Math.round(cierre.value.promedio_dias)))
const formatoDiasCorto = (v: number) => formatoDias(v).replace(' días', ' d').replace(' día', ' d')
</script>

<template>
  <div class="space-y-6" data-testid="vista-operativa">
    <div class="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <TarjetaIndicador
        titulo="Postulaciones del período"
        :icono="Users"
        tono="marca"
        :valor="embudo.postulaciones ? formatoNumero(embudo.postulaciones) : null"
        :detalle="detallePostulaciones(datos)"
        :ayuda="embudo.criterio"
        test-id="kpi-postulaciones"
      />
      <TarjetaIndicador
        titulo="Tiempo promedio de cierre"
        :icono="Clock"
        tono="violeta"
        :valor="diasRedondeados === null ? null : formatoNumero(diasRedondeados)"
        :unidad="diasRedondeados === 1 ? 'día' : 'días'"
        :detalle="detalleCierre(datos)"
        :ayuda="cierre.criterio"
        test-id="kpi-cierre"
      />
      <TarjetaIndicador
        titulo="Tasa de cancelación"
        :icono="PauseCircle"
        tono="naranja"
        :valor="cancelacion.tasa === null ? null : formatoPorcentaje(cancelacion.tasa)"
        :detalle="detalleCancelacion(datos)"
        :ayuda="cancelacion.criterio"
        test-id="kpi-cancelacion"
      />
      <TarjetaIndicador
        titulo="Aceptación de ofertas"
        :icono="Handshake"
        tono="verde"
        :valor="ofertas.tasa === null ? null : formatoPorcentaje(ofertas.tasa)"
        :ayuda="ofertas.criterio"
        :no-disponible="!ofertas.disponible"
        :motivo="ofertas.motivo_no_disponible"
        test-id="kpi-ofertas"
      />
    </div>

    <div class="grid grid-cols-1 items-stretch gap-6 xl:grid-cols-3">
      <PanelEmbudo :embudo="embudo" clase-embudo="xl:col-span-2" />
    </div>

    <div class="grid grid-cols-1 items-stretch gap-6 xl:grid-cols-3">
      <PanelSeccion
        titulo="Tiempo promedio de cierre"
        subtitulo="Días calendario desde la apertura hasta el cierre exitoso (Ganada)"
        :icono="Timer"
        tono="violeta"
        :ayuda="cierre.criterio"
        test-id="panel-cierre"
      >
        <GraficoMensual
          v-if="variosMeses"
          :puntos="puntosCierre(datos)"
          :formato="formatoDiasCorto"
          nombre-valor="Promedio de días"
          :hay-datos="cierre.busquedas_cerradas > 0"
          vacio="Sin datos: ninguna búsqueda se cerró con éxito en el período."
          :color="COLOR.violeta"
          test-id="grafico-cierre"
        />
        <div v-else class="rounded-xl bg-accent-purple-50/60 px-5 py-4" data-testid="cierre-resultado">
          <p v-if="cierre.busquedas_cerradas" class="text-[15px] leading-relaxed text-dark-700">
            {{ datos.filtros.periodo.etiqueta }}:
            <strong class="text-xl font-bold text-accent-purple-700">{{ formatoDias(cierre.promedio_dias) }}</strong> de
            promedio sobre
            <strong class="font-bold text-dark-900">{{
              formatoNumero(cierre.busquedas_cerradas) + (cierre.busquedas_cerradas === 1 ? ' búsqueda cerrada' : ' búsquedas cerradas')
            }}</strong
            >.
          </p>
          <p v-else class="text-[15px] text-dark-700">
            <strong class="font-semibold text-dark-900">Sin datos:</strong> ninguna búsqueda se cerró con éxito en el
            período.
          </p>
          <p class="mt-1.5 text-sm text-dark-500">La evolución mensual se ve al elegir un trimestre, un año o todo el historial.</p>
        </div>
        <ul v-if="notas.length" class="mt-4 space-y-1 text-xs text-dark-500" data-testid="notas-cierre">
          <li v-for="nota in notas" :key="nota" class="flex gap-1.5"><Info class="mt-0.5 h-3.5 w-3.5 shrink-0" /> {{ nota }}</li>
        </ul>
      </PanelSeccion>

      <PanelCancelacion class="xl:col-span-2" :cancelacion="cancelacion" />
    </div>

    <PanelSeccion
      v-if="embudo.evolucion.length > 1"
      titulo="Postulaciones por mes"
      subtitulo="Iniciadas en cada mes y hasta qué etapa llegaron"
      :icono="BarChart3"
      tono="marca"
      :ayuda="embudo.criterio"
      test-id="panel-postulaciones-mes"
    >
      <GraficoBarrasAgrupadas
        :meses="postulacionesPorMes.meses"
        :series="postulacionesPorMes.series"
        :hay-datos="embudo.postulaciones > 0"
        vacio="Sin datos: no hay postulaciones iniciadas en el período."
        test-id="grafico-postulaciones"
      />
      <p class="mt-3 text-xs text-dark-500">Las postulaciones de los meses más recientes pueden seguir avanzando.</p>
    </PanelSeccion>
  </div>
</template>
