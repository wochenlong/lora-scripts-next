<script setup lang="ts">
import { computed, ref, watch } from "vue"
import { useI18n } from "vue-i18n"
import { chatEndpoint, isLoopback } from "../api/chatEndpoint"
import { llmApi } from "../api/llm"

const props = defineProps<{
  provider?: { name: string; models: string[] }
  endpoint: string
  credential: string
  modelValue: string
  disabled?: boolean
  fresh?: boolean
  local?: boolean
}>()
const emit = defineEmits<{ "update:modelValue": [model: string] }>()
const { t } = useI18n()
const fetched = ref<string[]>([])
const options = computed(() => fetched.value.length ? fetched.value : props.provider?.models ?? [])
const state = ref<"" | "fetchingModels" | "builtinModels" | "manualModel">("")
let edited = false

function choose(value: string) {
  edited = true
  emit("update:modelValue", value.trim())
}

watch(() => [props.provider?.name, props.credential, props.endpoint, props.local] as const, ([name, raw, address, local], _, cleanup) => {
  fetched.value = []
  state.value = ""
  const key = (raw || "").trim()
  const endpoint = local || !name ? chatEndpoint(address) : undefined
  if (local && !isLoopback(address)) return
  if ((!name && !endpoint) || (!local && !key) || key.includes("*") || props.disabled) return
  const controller = new AbortController()
  const timer = setTimeout(async () => {
    state.value = "fetchingModels"
    try {
      const { models } = await llmApi.providerModels(local ? "local" : name || "custom", key, controller.signal, endpoint)
      if (controller.signal.aborted || !models?.length) return
      fetched.value = models
      if (props.fresh && !props.disabled && !edited && !models.includes(props.modelValue)) {
        emit("update:modelValue", models[0]!)
      }
    } catch {
      // Never surface a transport error that might include request details.
    } finally {
      if (!controller.signal.aborted) state.value = fetched.value.length ? "" : name && !local ? "builtinModels" : "manualModel"
    }
  }, 800)
  cleanup(() => { clearTimeout(timer); controller.abort() })
})
</script>

<template>
  <div>
  <div class="model-field">
    <label>{{ t("llm.model") }}
      <input :value="modelValue" :disabled="disabled" placeholder="Model ID" autocomplete="off" @input="choose(($event.target as HTMLInputElement).value)" />
    </label>
    <select v-if="options.length" :aria-label="t('llm.model')" class="llm-model-preset" :value="modelValue" :disabled="disabled" @change="choose(($event.target as HTMLSelectElement).value)">
      <option v-for="id in options" :key="id" :value="id">{{ id }}</option>
    </select>
  </div>
  <small v-if="state" role="status">{{ t('llm.' + state) }}</small>
  </div>
</template>

<style scoped>
.model-field { position: relative; min-width: 0; }
.model-field label { font-size: 14px; font-weight: 500; }
.model-field input:not([type=checkbox]) { padding-right: 42px; height: 40px; box-sizing: border-box; }
.model-field select.llm-model-preset { position: absolute; right: 2px; bottom: 2px; width: 34px; height: 36px; min-height: 0; padding: 0; border: none; background: transparent; color: transparent; cursor: pointer; appearance: none; }
.model-field select option { color: var(--text); background: var(--surface); }
.model-field:has(select)::after { content: ""; position: absolute; right: 16px; bottom: 18px; width: 6px; height: 6px; border: solid var(--text-soft); border-width: 0 1px 1px 0; transform: rotate(45deg); pointer-events: none; }
</style>
