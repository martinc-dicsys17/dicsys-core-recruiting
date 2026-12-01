<script setup lang="ts">
import { Check, UserCheck, X } from '@lucide/vue'
import { computed, ref, watch } from 'vue'

import { formatearFechaHora } from '../../busqueda-detalle/presentacion'
import { fechaCorta, fechaLocalISO } from '../composables/useOfertas'
import type { CandidatoPipeline, Incorporacion } from '../types'
import ModalPipeline from './ModalPipeline.vue'

/**
 * «Incorporación» de una postulación: llegar a la etapa Ingreso no es haber empezado a trabajar, así que acá se confirma
 * la fecha real de incorporación (la primera vez), se corrige con su motivo y se ve quién lo hizo y cuándo. La búsqueda
 * se cierra como Ganada al confirmar la última vacante. El backend valida todo igual.
 */
const props = defineProps<{
  candidato: CandidatoPipeline
  busqueda: string
  incorporacion: Incorporacion | undefined
  cargando: boolean
  error: string
  guardando: boolean
  /** Permiso de confirmar y corregir incorporaciones (el grupo EXTERNOS no lo tiene). */
  puedeOperar: boolean
}>()
const emit = defineEmits<{
  cerrar: []
  confirmar: [fecha: string, motivo: string | null]
  corregir: [fecha: string, motivo: string]
}>()

const hoy = fechaLocalISO()
const fecha = ref(hoy)
const observacion = ref('')
const fechaNueva = ref('')
const motivoCorreccion = ref('')

// Al conocer la fecha confirmada, la corrección parte de ella
watch(
  () => props.incorporacion?.fecha_incorporacion,
  (actual) => {
    fechaNueva.value = actual ?? ''
    motivoCorreccion.value = ''
  },
  { immediate: true },
)

const errorFecha = computed(() => {
  if (!fecha.value) return 'Indicá la fecha real de incorporación.'
  if (fecha.value > hoy) return 'La fecha de incorporación no puede ser futura.'
  return ''
})
const errorCorreccion = computed(() => {
  if (!fechaNueva.value) return 'Indicá la nueva fecha de incorporación.'
  if (fechaNueva.value > hoy) return 'La fecha de incorporación no puede ser futura.'
  if (fechaNueva.value === props.incorporacion?.fecha_incorporacion) return 'Indicá una fecha distinta a la confirmada.'
  if (motivoCorreccion.value.trim().length < 3) return 'Indicá el motivo de la corrección.'
  return ''
})

const fechaHora = (iso: string | null): string => formatearFechaHora(iso)

const BOTON =
  'px-4 py-2 text-sm font-semibold text-white bg-primary-600 hover:bg-primary-700 disabled:opacity-50 disabled:cursor-not-allowed rounded-xl shadow-soft inline-flex items-center gap-1.5 cursor-pointer'
</script>

<template>
  <ModalPipeline ancho="max-w-lg w-full p-6 gap-4 max-h-[90vh] overflow-y-auto" data-testid="modal-incorporacion" @cerrar="emit('cerrar')">
    <div class="flex items-start justify-between">
      <div class="flex items-center gap-3">
        <span class="p-2 bg-emerald-50 text-emerald-600 rounded-xl"><UserCheck class="w-5 h-5" /></span>
        <div>
          <h3 class="text-lg font-bold text-dark-900">Incorporación</h3>
          <p class="text-xs text-dark-500">{{ 'Candidato: ' + (candidato.nombre || '') }}</p>
          <p class="text-xs text-dark-500">{{ 'Búsqueda: ' + busqueda }}</p>
        </div>
      </div>
      <button type="button" class="text-dark-400 hover:text-dark-600 p-1" aria-label="Cerrar" @click="emit('cerrar')">
        <X class="w-5 h-5" />
      </button>
    </div>

    <p v-if="cargando" class="text-sm text-dark-500" role="status">Cargando...</p>
    <p v-else-if="error" class="text-sm text-rose-600" data-testid="incorporacion-error-carga">{{ error }}</p>

    <template v-else-if="incorporacion">
      <p class="text-xs text-dark-600" data-testid="incorporacion-vacantes">
        Vacantes cubiertas: <strong>{{ incorporacion.vacantes_cubiertas }} de {{ incorporacion.vacantes }}</strong>
        · pendientes: <strong>{{ incorporacion.vacantes_pendientes }}</strong>
      </p>

      <div class="flex items-center gap-2 text-sm text-dark-700">
        <span class="font-semibold">Estado de la incorporación:</span>
        <span
          class="inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold"
          :class="incorporacion.confirmada ? 'bg-emerald-50 text-emerald-800 border-emerald-200' : 'bg-amber-50 text-amber-800 border-amber-200'"
          data-testid="incorporacion-estado"
          >{{ incorporacion.confirmada ? 'Confirmada' : 'Pendiente de confirmar' }}</span
        >
      </div>

      <!-- Confirmada: fecha real y quién la confirmó -->
      <div v-if="incorporacion.confirmada" class="rounded-xl border border-emerald-200 bg-emerald-50/60 p-3.5 text-sm text-dark-800 space-y-1" data-testid="incorporacion-datos">
        <p>
          Fecha real de incorporación:
          <strong data-testid="incorporacion-fecha">{{ fechaCorta(incorporacion.fecha_incorporacion ?? '') }}</strong>
        </p>
        <p class="text-xs text-dark-600" data-testid="incorporacion-confirmo">
          Confirmada por {{ incorporacion.ingreso_confirmado_por || 'un usuario no identificado' }} el
          {{ fechaHora(incorporacion.ingreso_confirmado_at) }}
        </p>
        <p v-if="incorporacion.fecha_incorporacion_actualizada_at" class="text-xs text-dark-600" data-testid="incorporacion-corrigio">
          Última corrección de la fecha por {{ incorporacion.fecha_incorporacion_actualizada_por || 'un usuario no identificado' }}
          el {{ fechaHora(incorporacion.fecha_incorporacion_actualizada_at) }}
        </p>
      </div>

      <!-- Confirmar por primera vez -->
      <div v-if="incorporacion.confirmable && puedeOperar" class="rounded-xl border border-dark-200 p-3.5 space-y-3" data-testid="incorporacion-confirmar">
        <p class="text-xs text-dark-500">
          Llegar a Ingreso no significa que la persona haya empezado: confirmá la fecha real en que se incorporó.
        </p>
        <div>
          <label for="fechaIncorporacion" class="block text-xs font-semibold text-dark-700 mb-1">Fecha real de incorporación</label>
          <input
            id="fechaIncorporacion"
            v-model="fecha"
            type="date"
            :max="hoy"
            class="w-full px-3.5 py-2 bg-white border border-dark-200 rounded-xl text-sm"
            data-testid="incorporacion-fecha-input"
          />
        </div>
        <div>
          <label for="observacionIncorporacion" class="block text-xs font-semibold text-dark-700 mb-1">Observación (opcional)</label>
          <input
            id="observacionIncorporacion"
            v-model="observacion"
            type="text"
            maxlength="500"
            class="w-full px-3.5 py-2 bg-white border border-dark-200 rounded-xl text-sm"
            data-testid="incorporacion-observacion"
          />
        </div>
        <p v-if="errorFecha" class="text-[11px] text-rose-600" data-testid="incorporacion-error">{{ errorFecha }}</p>
        <button
          type="button"
          :disabled="!!errorFecha || guardando"
          data-testid="confirmar-incorporacion-guardar"
          :class="BOTON"
          @click="emit('confirmar', fecha, observacion.trim() || null)"
        >
          <Check class="w-4 h-4" /><span>{{ guardando ? 'Guardando...' : 'Confirmar incorporación' }}</span>
        </button>
      </div>
      <p v-else-if="!incorporacion.confirmada" class="text-xs text-dark-500" data-testid="incorporacion-no-confirmable">
        {{
          incorporacion.confirmable
            ? 'No tenés permiso para confirmar incorporaciones.'
            : incorporacion.vacantes_pendientes === 0 || incorporacion.busqueda_estado === 'Ganada'
              ? 'La búsqueda ya está cerrada: no se pueden confirmar más incorporaciones.'
              : incorporacion.busqueda_estado === 'Cancelada'
                ? 'La búsqueda está Cancelada: no se pueden confirmar incorporaciones.'
                : 'Solo se confirma la incorporación de quien llegó a la etapa Ingreso.'
        }}
      </p>

      <!-- Corregir la fecha ya confirmada -->
      <div v-if="incorporacion.confirmada && puedeOperar" class="rounded-xl border border-dark-200 p-3.5 space-y-3" data-testid="incorporacion-corregir">
        <p class="text-xs font-semibold text-dark-700">Corregir la fecha de incorporación</p>
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label for="fechaCorregida" class="block text-xs font-semibold text-dark-700 mb-1">Nueva fecha</label>
            <input
              id="fechaCorregida"
              v-model="fechaNueva"
              type="date"
              :max="hoy"
              class="w-full px-3.5 py-2 bg-white border border-dark-200 rounded-xl text-sm"
              data-testid="incorporacion-fecha-nueva"
            />
          </div>
          <div>
            <label for="motivoCorreccion" class="block text-xs font-semibold text-dark-700 mb-1">
              Motivo <span class="text-rose-500">*</span>
            </label>
            <input
              id="motivoCorreccion"
              v-model="motivoCorreccion"
              type="text"
              maxlength="500"
              class="w-full px-3.5 py-2 bg-white border border-dark-200 rounded-xl text-sm"
              data-testid="incorporacion-motivo-correccion"
            />
          </div>
        </div>
        <p v-if="errorCorreccion && motivoCorreccion" class="text-[11px] text-rose-600" data-testid="incorporacion-error-correccion">
          {{ errorCorreccion }}
        </p>
        <button
          type="button"
          :disabled="!!errorCorreccion || guardando"
          data-testid="corregir-incorporacion"
          :class="BOTON"
          @click="emit('corregir', fechaNueva, motivoCorreccion.trim())"
        >
          <Check class="w-4 h-4" /><span>{{ guardando ? 'Guardando...' : 'Guardar corrección' }}</span>
        </button>
      </div>

      <!-- Auditoría -->
      <div>
        <h4 class="text-xs font-bold uppercase tracking-wide text-dark-500 mb-1.5">Historial de la incorporación</h4>
        <p v-if="!incorporacion.historial.length" class="text-xs text-dark-500" data-testid="incorporacion-historial-vacio">
          Todavía no hay confirmaciones registradas.
        </p>
        <ul v-else class="space-y-1.5" data-testid="incorporacion-historial">
          <li v-for="h in incorporacion.historial" :key="h.id" class="rounded-lg bg-dark-50 px-3 py-2 text-xs text-dark-700">
            <span class="font-semibold">{{
              h.fecha_anterior ? `${fechaCorta(h.fecha_anterior)} → ${fechaCorta(h.fecha_nueva)}` : `Confirmada: ${fechaCorta(h.fecha_nueva)}`
            }}</span>
            <span class="text-dark-500"> · {{ h.usuario_nombre || 'Usuario no identificado' }} · {{ fechaHora(h.fecha_modificacion) }}</span>
            <span v-if="h.motivo" class="block text-dark-600">Motivo: {{ h.motivo }}</span>
          </li>
        </ul>
      </div>
    </template>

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
