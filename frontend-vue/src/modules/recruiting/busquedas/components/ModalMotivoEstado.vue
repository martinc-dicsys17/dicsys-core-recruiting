<script setup lang="ts">
import { Check, X } from '@lucide/vue'
import { computed, ref } from 'vue'

import ModalPipeline from '../../pipeline/components/ModalPipeline.vue'
import { CATEGORIAS_MOTIVO, type CategoriaMotivo, type MotivoEstado } from '../motivos'

/**
 * Pide el motivo de un cambio de estado de una búsqueda (suspender, cancelar o cerrar anticipadamente): la categoría
 * es obligatoria y la descripción es opcional. El backend valida lo mismo.
 */
defineProps<{
  titulo: string
  /** Qué va a pasar, en una o dos frases. */
  aviso: string
  confirmar: string
  guardando: boolean
  /** `peligro` para cancelar; `neutro` para el resto. */
  tono?: 'peligro' | 'neutro'
}>()
const emit = defineEmits<{ cerrar: []; confirmar: [motivo: MotivoEstado] }>()

const categoria = ref<CategoriaMotivo | ''>('')
const descripcion = ref('')
const intento = ref(false)
const error = computed(() => (intento.value && !categoria.value ? 'Elegí la categoría del motivo.' : ''))

function aceptar(): void {
  intento.value = true
  if (!categoria.value) return
  emit('confirmar', { motivo_categoria: categoria.value, motivo_descripcion: descripcion.value.trim() || null })
}
</script>

<template>
  <ModalPipeline ancho="max-w-md w-full p-6 gap-4" data-testid="modal-motivo-estado" @cerrar="emit('cerrar')">
    <div class="flex items-start justify-between">
      <h3 class="text-lg font-bold text-dark-900">{{ titulo }}</h3>
      <button type="button" class="text-dark-400 hover:text-dark-600 p-1" aria-label="Cerrar" @click="emit('cerrar')">
        <X class="w-5 h-5" />
      </button>
    </div>
    <p class="text-sm text-dark-600" data-testid="motivo-aviso">{{ aviso }}</p>

    <div>
      <label for="motivoCategoria" class="block text-xs font-semibold text-dark-700 mb-1">
        Categoría del motivo <span class="text-rose-500">*</span>
      </label>
      <select
        id="motivoCategoria"
        v-model="categoria"
        data-testid="motivo-categoria"
        class="w-full px-3.5 py-2 bg-white border border-dark-200 rounded-xl text-sm text-dark-700 cursor-pointer"
      >
        <option value="" disabled>Seleccionar categoría...</option>
        <option v-for="c in CATEGORIAS_MOTIVO" :key="c.valor" :value="c.valor">{{ c.etiqueta }}</option>
      </select>
      <p v-if="error" class="text-[11px] text-rose-600 mt-1" data-testid="motivo-error">{{ error }}</p>
    </div>

    <div>
      <label for="motivoDescripcion" class="block text-xs font-semibold text-dark-700 mb-1">Descripción adicional (opcional)</label>
      <textarea
        id="motivoDescripcion"
        v-model="descripcion"
        rows="3"
        maxlength="1000"
        data-testid="motivo-descripcion"
        placeholder="Detalle del motivo..."
        class="w-full px-3.5 py-2 bg-white border border-dark-200 rounded-xl text-sm resize-none"
      ></textarea>
    </div>

    <div class="flex justify-end gap-2 pt-2 border-t border-dark-100">
      <button
        type="button"
        :disabled="guardando"
        class="px-4 py-2.5 text-sm font-semibold text-dark-600 hover:bg-dark-100 rounded-xl cursor-pointer disabled:opacity-50"
        data-testid="motivo-cancelar"
        @click="emit('cerrar')"
      >
        Volver
      </button>
      <button
        type="button"
        :disabled="guardando"
        data-testid="motivo-confirmar"
        class="px-4 py-2.5 text-sm font-semibold text-white rounded-xl shadow-soft inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
        :class="tono === 'peligro' ? 'bg-rose-600 hover:bg-rose-700' : 'bg-primary-600 hover:bg-primary-700'"
        @click="aceptar"
      >
        <Check class="w-4 h-4" /><span>{{ guardando ? 'Guardando...' : confirmar }}</span>
      </button>
    </div>
  </ModalPipeline>
</template>
