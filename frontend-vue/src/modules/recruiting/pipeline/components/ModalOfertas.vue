<script setup lang="ts">
import { Check, FileText, X } from '@lucide/vue'
import { computed, ref } from 'vue'

import { fechaCorta, fechaLocalISO } from '../composables/useOfertas'
import type { CandidatoPipeline, EstadoOferta, Oferta } from '../types'
import ModalPipeline from './ModalPipeline.vue'

/**
 * «Ofertas» de una postulación: registrar la oferta enviada (nace Pendiente), marcarla Aceptada o Rechazada con la fecha
 * de respuesta y ver el historial. A lo sumo hay una oferta Pendiente por postulación. El backend valida todo igual.
 */
const props = defineProps<{
  candidato: CandidatoPipeline
  busqueda: string
  /** Ofertas del candidato en esta búsqueda, la más reciente primero. */
  ofertas: Oferta[]
  guardando: boolean
  /** False en una búsqueda Ganada: solo consulta. */
  puedeOperar: boolean
}>()
const emit = defineEmits<{
  cerrar: []
  registrar: [fechaEnvio: string]
  responder: [ofertaId: string, estado: 'Aceptada' | 'Rechazada', fechaRespuesta: string]
}>()

const hoy = fechaLocalISO()
const pendiente = computed(() => props.ofertas.find((o) => o.estado === 'Pendiente'))
const actual = computed(() => props.ofertas[0])

const fechaEnvio = ref(hoy)
const respuesta = ref<'Aceptada' | 'Rechazada'>('Aceptada')
const fechaRespuesta = ref(hoy)

const errorEnvio = computed(() => {
  if (!fechaEnvio.value) return 'Indicá la fecha de envío.'
  if (fechaEnvio.value > hoy) return 'La fecha de envío no puede ser futura.'
  return ''
})
const errorRespuesta = computed(() => {
  if (!pendiente.value) return ''
  if (!fechaRespuesta.value) return 'Indicá la fecha de respuesta.'
  if (fechaRespuesta.value < pendiente.value.fecha_envio) return 'La fecha de respuesta no puede ser anterior al envío.'
  if (fechaRespuesta.value > hoy) return 'La fecha de respuesta no puede ser futura.'
  return ''
})

const ESTILO: Record<EstadoOferta, string> = {
  Pendiente: 'bg-amber-50 text-amber-800 border-amber-200',
  Aceptada: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  Rechazada: 'bg-rose-50 text-rose-800 border-rose-200',
}
</script>

<template>
  <ModalPipeline ancho="max-w-lg w-full p-6 gap-4" data-testid="modal-ofertas" @cerrar="emit('cerrar')">
    <div class="flex items-start justify-between">
      <div class="flex items-center gap-3">
        <span class="p-2 bg-primary-50 text-primary-600 rounded-xl"><FileText class="w-5 h-5" /></span>
        <div>
          <h3 class="text-lg font-bold text-dark-900">Ofertas laborales</h3>
          <p class="text-xs text-dark-500">{{ 'Candidato: ' + (candidato.nombre || '') }}</p>
          <p class="text-xs text-dark-500">{{ 'Búsqueda: ' + busqueda }}</p>
        </div>
      </div>
      <button type="button" class="text-dark-400 hover:text-dark-600 p-1" aria-label="Cerrar" @click="emit('cerrar')">
        <X class="w-5 h-5" />
      </button>
    </div>

    <div class="flex items-center gap-2 text-sm text-dark-700">
      <span class="font-semibold">Estado actual de la oferta:</span>
      <span
        v-if="actual"
        class="inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold"
        :class="ESTILO[actual.estado]"
        data-testid="oferta-estado-actual"
        >{{ actual.estado }}</span
      >
      <span v-else class="text-dark-500" data-testid="oferta-estado-actual">Sin oferta registrada</span>
    </div>

    <!-- Responder la oferta Pendiente -->
    <div
      v-if="pendiente && puedeOperar"
      class="rounded-xl border border-amber-200 bg-amber-50/60 p-3.5 space-y-3"
      data-testid="oferta-responder"
    >
      <p class="text-xs font-semibold text-amber-900">
        Oferta enviada el {{ fechaCorta(pendiente.fecha_envio) }}, pendiente de respuesta
      </p>
      <div class="flex gap-4 text-sm">
        <label class="inline-flex items-center gap-1.5 cursor-pointer">
          <input v-model="respuesta" type="radio" value="Aceptada" data-testid="oferta-aceptada" /> Aceptada
        </label>
        <label class="inline-flex items-center gap-1.5 cursor-pointer">
          <input v-model="respuesta" type="radio" value="Rechazada" data-testid="oferta-rechazada" /> Rechazada
        </label>
      </div>
      <div>
        <label for="fechaRespuesta" class="block text-xs font-semibold text-dark-700 mb-1">Fecha de respuesta</label>
        <input
          id="fechaRespuesta"
          v-model="fechaRespuesta"
          type="date"
          :min="pendiente.fecha_envio"
          :max="hoy"
          class="w-full px-3.5 py-2 bg-white border border-dark-200 rounded-xl text-sm"
          data-testid="oferta-fecha-respuesta"
        />
        <p v-if="errorRespuesta" class="text-[11px] text-rose-600 mt-1" data-testid="oferta-error">{{ errorRespuesta }}</p>
      </div>
      <button
        type="button"
        :disabled="!!errorRespuesta || guardando"
        data-testid="confirmar-respuesta"
        class="px-4 py-2 text-sm font-semibold text-white bg-primary-600 hover:bg-primary-700 disabled:opacity-50 disabled:cursor-not-allowed rounded-xl shadow-soft inline-flex items-center gap-1.5 cursor-pointer"
        @click="emit('responder', pendiente.id, respuesta, fechaRespuesta)"
      >
        <Check class="w-4 h-4" /><span>{{ guardando ? 'Guardando...' : 'Registrar respuesta' }}</span>
      </button>
    </div>

    <!-- Registrar una oferta nueva -->
    <div v-else-if="puedeOperar" class="rounded-xl border border-dark-200 p-3.5 space-y-3" data-testid="oferta-registrar">
      <p class="text-xs text-dark-500">Registrá la oferta cuando efectivamente se la enviaste al candidato.</p>
      <div class="grid grid-cols-2 gap-3">
        <div>
          <label for="fechaEnvio" class="block text-xs font-semibold text-dark-700 mb-1">Fecha de envío</label>
          <input
            id="fechaEnvio"
            v-model="fechaEnvio"
            type="date"
            :max="hoy"
            class="w-full px-3.5 py-2 bg-white border border-dark-200 rounded-xl text-sm"
            data-testid="oferta-fecha-envio"
          />
        </div>
        <div>
          <label for="estadoInicial" class="block text-xs font-semibold text-dark-700 mb-1">Estado inicial</label>
          <input
            id="estadoInicial"
            type="text"
            disabled
            value="Pendiente"
            class="w-full px-3.5 py-2 bg-dark-50 border border-dark-200 rounded-xl text-sm text-dark-700 cursor-not-allowed"
          />
        </div>
      </div>
      <p v-if="errorEnvio" class="text-[11px] text-rose-600" data-testid="oferta-error">{{ errorEnvio }}</p>
      <button
        type="button"
        :disabled="!!errorEnvio || guardando"
        data-testid="confirmar-oferta"
        class="px-4 py-2 text-sm font-semibold text-white bg-primary-600 hover:bg-primary-700 disabled:opacity-50 disabled:cursor-not-allowed rounded-xl shadow-soft inline-flex items-center gap-1.5 cursor-pointer"
        @click="emit('registrar', fechaEnvio)"
      >
        <Check class="w-4 h-4" /><span>{{ guardando ? 'Guardando...' : 'Registrar oferta' }}</span>
      </button>
    </div>

    <!-- Historial -->
    <div>
      <h4 class="text-xs font-bold uppercase tracking-wide text-dark-500 mb-1.5">Historial de ofertas</h4>
      <p v-if="!ofertas.length" class="text-xs text-dark-500" data-testid="oferta-historial-vacio">
        Todavía no hay ofertas registradas.
      </p>
      <ul v-else class="space-y-1.5" data-testid="oferta-historial">
        <li
          v-for="o in ofertas"
          :key="o.id"
          class="flex flex-wrap items-center gap-2 rounded-lg bg-dark-50 px-3 py-2 text-xs text-dark-700"
        >
          <span class="inline-flex rounded-full border px-2 py-0.5 font-bold" :class="ESTILO[o.estado]">{{ o.estado }}</span>
          <span>Enviada el {{ fechaCorta(o.fecha_envio) }}</span>
          <span v-if="o.fecha_respuesta">· respondida el {{ fechaCorta(o.fecha_respuesta) }}</span>
          <span v-if="o.registrado_por" class="text-dark-400">· por {{ o.registrado_por }}</span>
        </li>
      </ul>
    </div>

    <div class="flex justify-end pt-2 border-t border-dark-100">
      <button
        type="button"
        class="px-4 py-2.5 text-sm font-semibold text-dark-600 hover:bg-dark-100 rounded-xl cursor-pointer"
        @click="emit('cerrar')"
      >
        Cerrar
      </button>
    </div>
  </ModalPipeline>
</template>
