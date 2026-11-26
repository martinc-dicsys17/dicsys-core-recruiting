<script setup lang="ts">
import { Ban, Clock, Filter, Handshake, Info, PauseCircle, Users } from '@lucide/vue'
import { computed } from 'vue'

import { etiquetaMes, formatoDias, formatoNumero, formatoPorcentaje } from '../filtros'
import {
  detalleCancelacion,
  detalleCierre,
  detallePostulaciones,
  notasCierre,
  puntosCierre,
} from '../presentacion'
import type { MetricasDashboard } from '../types'
import AyudaMetrica from './AyudaMetrica.vue'
import DistribucionActual from './DistribucionActual.vue'
import EmbudoConversion from './EmbudoConversion.vue'
import GraficoMensual from './GraficoMensual.vue'
import TarjetaIndicador from './TarjetaIndicador.vue'

/**
 * Vista operativa: el detalle de cada métrica para el seguimiento del equipo (base de cada cálculo, evolución por
 * mes, distribución actual del pipeline y limitaciones). Misma respuesta que la gerencial.
 */
const props = defineProps<{ datos: MetricasDashboard }>()

const cierre = computed(() => props.datos.tiempo_cierre)
const embudo = computed(() => props.datos.embudo)
const ofertas = computed(() => props.datos.aceptacion_ofertas)
const cancelacion = computed(() => props.datos.cancelacion)
const variosMeses = computed(() => cierre.value.evolucion.length > 1)
const formatoDiasCorto = (v: number) => formatoDias(v).replace(' días', ' d').replace(' día', ' d')

const TARJETA = 'rounded-2xl border border-dark-200 bg-white p-6 shadow-xs'
</script>

<template>
  <div class="space-y-6" data-testid="vista-operativa">
    <div class="grid grid-cols-[repeat(auto-fit,minmax(15rem,1fr))] gap-4">
      <TarjetaIndicador
        titulo="Tiempo promedio de cierre"
        :icono="Clock"
        :valor="cierre.promedio_dias === null ? null : formatoDias(cierre.promedio_dias)"
        :detalle="detalleCierre(datos)"
        :ayuda="cierre.criterio"
        test-id="kpi-cierre"
      />
      <TarjetaIndicador
        titulo="Postulaciones del período"
        :icono="Users"
        :valor="embudo.postulaciones ? formatoNumero(embudo.postulaciones) : null"
        :detalle="detallePostulaciones(datos)"
        :ayuda="embudo.criterio"
        test-id="kpi-postulaciones"
      />
      <TarjetaIndicador
        titulo="Tasa de aceptación de ofertas"
        :icono="Handshake"
        :valor="ofertas.tasa === null ? null : formatoPorcentaje(ofertas.tasa)"
        :ayuda="ofertas.criterio"
        :no-disponible="!ofertas.disponible"
        motivo="El sistema no registra las ofertas ni su resultado."
        test-id="kpi-ofertas"
      />
      <TarjetaIndicador
        titulo="Tasa de cancelación de búsquedas"
        :icono="PauseCircle"
        :valor="cancelacion.tasa === null ? null : formatoPorcentaje(cancelacion.tasa)"
        :detalle="detalleCancelacion(datos)"
        :ayuda="cancelacion.criterio"
        test-id="kpi-cancelacion"
      />
    </div>

    <!-- 4.1 Tiempo promedio de cierre -->
    <section :class="TARJETA" aria-labelledby="titulo-cierre" data-testid="panel-cierre">
      <header class="mb-4 flex items-start justify-between gap-4">
        <div>
          <h2 id="titulo-cierre" class="text-lg font-semibold text-dark-900">Tiempo promedio de cierre</h2>
          <p class="text-sm text-dark-500">Días calendario desde la apertura hasta el cierre exitoso (Ganada)</p>
        </div>
        <AyudaMetrica :texto="cierre.criterio" titulo="Tiempo promedio de cierre" />
      </header>
      <GraficoMensual
        v-if="variosMeses"
        :puntos="puntosCierre(datos)"
        :formato="formatoDiasCorto"
        nombre-valor="Promedio de días"
        :hay-datos="cierre.busquedas_cerradas > 0"
        vacio="Sin datos: ninguna búsqueda se cerró con éxito en el período."
        test-id="grafico-cierre"
      />
      <p v-else class="text-sm text-dark-600">
        <template v-if="cierre.busquedas_cerradas">
          {{ etiquetaMes(cierre.evolucion[0]?.mes ?? '', true) }}: {{ formatoDias(cierre.promedio_dias) }} de promedio
          sobre {{ formatoNumero(cierre.busquedas_cerradas) }}
          {{ cierre.busquedas_cerradas === 1 ? 'búsqueda cerrada' : 'búsquedas cerradas' }}.
        </template>
        <template v-else>Sin datos: ninguna búsqueda se cerró con éxito en el período.</template>
        <span class="text-dark-400"> La evolución mensual se ve al elegir Trimestre o Año.</span>
      </p>
      <ul v-if="notasCierre(datos).length" class="mt-4 space-y-1 text-xs text-dark-500" data-testid="notas-cierre">
        <li v-for="nota in notasCierre(datos)" :key="nota" class="flex gap-1.5">
          <Info class="mt-0.5 h-3.5 w-3.5 shrink-0" /> {{ nota }}
        </li>
      </ul>
    </section>

    <!-- 4.2 Embudo de conversión -->
    <section :class="TARJETA" aria-labelledby="titulo-embudo" data-testid="panel-embudo">
      <header class="mb-4 flex items-start justify-between gap-4">
        <div>
          <h2 id="titulo-embudo" class="flex items-center gap-2 text-lg font-semibold text-dark-900">
            <Filter class="h-4 w-4 text-primary-600" /> Embudo de conversión
          </h2>
          <p class="text-sm text-dark-500">
            Postulaciones iniciadas en el período y las etapas que alcanzaron (aunque después las hayan descartado)
          </p>
        </div>
        <AyudaMetrica :texto="embudo.criterio" titulo="Embudo de conversión" />
      </header>
      <div class="grid grid-cols-[repeat(auto-fit,minmax(22rem,1fr))] gap-8">
        <EmbudoConversion :embudo="embudo" />
        <div>
          <h3 class="text-sm font-semibold text-dark-800">Dónde están hoy</h3>
          <p class="mb-3 text-xs text-dark-500">
            Etapa actual de esas mismas postulaciones. No es lo que alcanzaron: una descartada figura en Descartados.
          </p>
          <DistribucionActual :distribucion="embudo.distribucion_actual" />
        </div>
      </div>

      <div v-if="embudo.evolucion.length > 1" class="mt-6 border-t border-dark-100 pt-4">
        <h3 class="mb-2 text-sm font-semibold text-dark-800">Por mes de postulación</h3>
        <table class="w-full text-left text-sm" data-testid="embudo-por-mes">
          <thead class="border-b border-dark-200 text-xs text-dark-500">
            <tr>
              <th class="py-2 font-semibold">Mes</th>
              <th class="py-2 text-right font-semibold">Postulados</th>
              <th class="py-2 text-right font-semibold">Entrevistas</th>
              <th class="py-2 text-right font-semibold">Ofertas</th>
              <th class="py-2 text-right font-semibold">Ingresos</th>
            </tr>
          </thead>
          <tbody class="tabular-nums">
            <tr v-for="m in embudo.evolucion" :key="m.mes" class="border-b border-dark-100">
              <td class="py-2 text-dark-800">{{ etiquetaMes(m.mes, true) }}</td>
              <td class="py-2 text-right">{{ formatoNumero(m.postulados) }}</td>
              <td class="py-2 text-right">{{ formatoNumero(m.entrevistas) }}</td>
              <td class="py-2 text-right">{{ formatoNumero(m.ofertas) }}</td>
              <td class="py-2 text-right">{{ formatoNumero(m.ingresos) }}</td>
            </tr>
          </tbody>
        </table>
        <p class="mt-2 text-xs text-dark-400">
          Las postulaciones de los meses más recientes pueden seguir avanzando.
        </p>
      </div>
    </section>

    <div class="grid grid-cols-[repeat(auto-fit,minmax(24rem,1fr))] gap-6">
      <!-- 4.3 Tasa de aceptación de ofertas -->
      <section :class="TARJETA" aria-labelledby="titulo-ofertas" data-testid="panel-ofertas">
        <header class="mb-3 flex items-start justify-between gap-4">
          <h2 id="titulo-ofertas" class="text-lg font-semibold text-dark-900">Tasa de aceptación de ofertas</h2>
          <AyudaMetrica :texto="ofertas.criterio" titulo="Tasa de aceptación de ofertas" />
        </header>
        <p class="mb-3 inline-flex items-center gap-1.5 rounded-md bg-dark-100 px-2 py-1 text-xs font-semibold text-dark-600">
          <Ban class="h-3.5 w-3.5" /> No disponible con los datos actuales
        </p>
        <p class="text-sm leading-relaxed text-dark-600" data-testid="ofertas-motivo">{{ ofertas.motivo_no_disponible }}</p>
        <p class="mt-3 text-sm leading-relaxed text-dark-600">
          <span class="font-semibold text-dark-800">Qué haría falta: </span>{{ ofertas.dato_necesario }}
        </p>
      </section>

      <!-- 4.4 Tasa de cancelación -->
      <section :class="TARJETA" aria-labelledby="titulo-cancelacion" data-testid="panel-cancelacion">
        <header class="mb-3 flex items-start justify-between gap-4">
          <div>
            <h2 id="titulo-cancelacion" class="text-lg font-semibold text-dark-900">Tasa de cancelación de búsquedas</h2>
            <p class="text-sm text-dark-500">Búsquedas abiertas en el período que hoy están Canceladas o Suspendidas</p>
          </div>
          <AyudaMetrica :texto="cancelacion.criterio" titulo="Tasa de cancelación de búsquedas" />
        </header>
        <dl class="grid grid-cols-3 gap-3 text-center">
          <div class="rounded-xl bg-dark-50 p-3">
            <dt class="text-xs text-dark-500">Abiertas en el período</dt>
            <dd class="text-xl font-bold text-dark-900" data-testid="cancelacion-abiertas">{{ formatoNumero(cancelacion.busquedas_abiertas) }}</dd>
          </div>
          <div class="rounded-xl bg-dark-50 p-3">
            <dt class="text-xs text-dark-500">Canceladas</dt>
            <dd class="text-xl font-bold text-dark-900" data-testid="cancelacion-canceladas">{{ formatoNumero(cancelacion.canceladas) }}</dd>
          </div>
          <div class="rounded-xl bg-dark-50 p-3">
            <dt class="text-xs text-dark-500">Suspendidas</dt>
            <dd class="text-xl font-bold text-dark-900" data-testid="cancelacion-suspendidas">{{ formatoNumero(cancelacion.suspendidas) }}</dd>
          </div>
        </dl>
        <p class="mt-3 text-sm text-dark-700">
          Tasa: <strong data-testid="cancelacion-tasa">{{ formatoPorcentaje(cancelacion.tasa) }}</strong>
        </p>
        <p class="mt-3 flex gap-1.5 text-xs leading-relaxed text-dark-500" data-testid="cancelacion-limitacion">
          <Info class="mt-0.5 h-3.5 w-3.5 shrink-0" /> {{ cancelacion.limitacion }}
        </p>
      </section>
    </div>
  </div>
</template>
