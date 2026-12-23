<script setup lang="ts">
import { useI18n } from "vue-i18n"
import { computed, ref } from "vue"
import { llmApi, type LocalSelection, type GgufCatalog, type LocalVisionStatus } from "../api/llm"

const props = defineProps<{ status: LocalVisionStatus; busy: boolean; locked?: boolean }>()
const emit = defineEmits<{ action: [action: "setup" | "start" | "stop" | "cancel" | "select", selection?: LocalSelection] }>()
const { t } = useI18n()
const choice = ref(props.status.model_id)
const repository = ref("")
const catalog = ref<GgufCatalog>()
const weights = ref("")
const projector = ref("")
const loading = ref(false)
const error = ref("")
const switching = computed(() => choice.value !== props.status.model_id)
const files = (vision: boolean) => catalog.value?.files.filter(([name]) => name.toLowerCase().includes("mmproj") === vision) || []
const size = (bytes: number) => (bytes / 1073741824).toFixed(2) + " GiB"
async function discover() {
  loading.value = true
  error.value = ""
  catalog.value = undefined
  weights.value = projector.value = ""
  try {
    catalog.value = await llmApi.discoverGguf(repository.value)
    weights.value = files(false)[0]?.[0] || ""
    if (files(true).length === 1) projector.value = files(true)[0][0]
  } catch (e) { error.value = e instanceof Error ? e.message : String(e) }
  finally { loading.value = false }
}
function applyModel() {
  const expected_id = props.status.model_id
  if (!expected_id) return
  if (choice.value !== "custom") emit("action", "select", { expected_id, model_id: choice.value })
  else if (catalog.value && weights.value) emit("action", "select", { expected_id, repository: catalog.value.repository, revision: catalog.value.revision, weights: weights.value, projector: projector.value })
}
</script>

<template>
  <section class="caption-local-runtime wide-field managed-vision-model">
    <p>{{ t("tagger.caption.localRuntimeHint") }}</p>
    <div v-if="status.models?.length" class="gguf-picker">
      <select v-model="choice" :aria-label="t('tagger.caption.localRuntimeTitle')" :disabled="busy || locked || ['installing','downloading','starting'].includes(status.state) || status.runtime_state === 'installing'">
        <option v-for="m in status.models" :key="m.id" :value="m.id">{{ m.name }} · {{ size(m.size_bytes) }} · {{ t(m.capabilities.includes('vision') ? 'tagger.caption.visionGguf' : 'tagger.caption.textGguf') }}</option>
        <option value="custom">{{ t('tagger.caption.addGguf') }}</option>
      </select>
      <template v-if="choice === 'custom'">
        <small>{{ t('tagger.caption.trustGguf') }}</small>
        <div><input v-model.trim="repository" :disabled="loading" placeholder="owner/repository" aria-label="Hugging Face" @input="catalog = undefined" /><button type="button" :disabled="!repository || loading" @click="discover">{{ t('tagger.caption.listGguf') }}</button></div>
        <p v-if="error" role="alert">{{ error }}</p>
        <template v-if="catalog">
          <label>{{ t('tagger.caption.weightsGguf') }}<select v-model="weights"><option v-for="[name, bytes] in files(false)" :key="name" :value="name">{{ name }} · {{ size(bytes) }}</option></select></label>
          <label>{{ t('tagger.caption.projGguf') }}<select v-model="projector"><option value="">{{ t('tagger.caption.textGguf') }}</option><option v-for="[name, bytes] in files(true)" :key="name" :value="name">{{ name }} · {{ size(bytes) }}</option></select></label>
        </template>
      </template>
      <small v-if="switching && status.state === 'running'">{{ t('tagger.caption.stopGguf') }}</small>
      <button v-else-if="switching" type="button" :disabled="busy || locked || (choice === 'custom' && (!catalog || !weights))" @click="applyModel">{{ t('tagger.caption.switchGguf') }}</button>
    </div>
    <template v-if="!switching || status.state === 'running'">
    <dl class="managed-model-facts">
      <template v-if="status.size_bytes && !status.models?.length"><dt>{{ t("llm.modelSize") }}</dt><dd>{{ (status.size_bytes / 1073741824).toFixed(2) }} GiB</dd></template>
      <template v-if="status.estimated_peak_rss_bytes"><dt>{{ t("llm.memoryEstimate") }}</dt><dd>{{ status.estimated_peak_rss_bytes ? (status.estimated_peak_rss_bytes / 1073741824).toFixed(2) + ' GiB' : t("llm.memoryUnknown") }}</dd></template>
      <dt>{{ t("llm.serviceStatus") }}</dt><dd role="status">{{ t('tagger.caption.localStates.' + status.state) }}</dd>
      <template v-if="status.runtime_state"><dt>{{ t("llm.runtimeStatus") }}</dt><dd>{{ status.runtime_state === 'ready' ? t('tagger.caption.localStates.ready') : status.runtime_state === 'installing' ? t('tagger.caption.localStates.installing') : status.runtime_state }}</dd></template>
    </dl>
    <p v-if="['installing', 'downloading'].includes(status.state) || status.runtime_state === 'installing'" class="managed-model-progress" role="status">{{ (status.downloaded_bytes / 1048576).toFixed(1) }} / {{ (status.total_bytes / 1048576).toFixed(1) }} MiB<template v-if="status.runtime_downloaded_bytes"> · {{ (status.runtime_downloaded_bytes / 1048576).toFixed(1) }} / {{ ((status.runtime_total_bytes || 0) / 1048576).toFixed(1) }} MiB</template></p>
    <p v-if="status.error" role="alert">{{ status.error }}</p>
    <button v-if="['installing', 'downloading'].includes(status.state) || status.runtime_state === 'installing'" type="button" :disabled="busy" @click="emit('action', 'cancel')">{{ t("tagger.caption.cancelInstall") }}</button>
    <button v-else-if="!status.installed || !status.runtime_installed" type="button" :disabled="busy || locked" @click="emit('action', 'setup')">{{ t("tagger.caption.setupLocal") }}</button>
    <button v-else-if="status.state !== 'running'" type="button" :disabled="busy || locked" @click="emit('action', 'start')">{{ t("tagger.caption.startLocal") }}</button>
    <button v-else type="button" :disabled="busy || locked" @click="emit('action', 'stop')">{{ t("tagger.caption.stopLocal") }}</button>
    </template>
  </section>
</template>

<style scoped>
.gguf-picker, .gguf-picker label { display: grid; gap: 8px; min-width: 0; grid-template-columns: minmax(0,1fr); }
.gguf-picker > div { display: flex; gap: 8px; }
.gguf-picker button { justify-self: start; white-space: nowrap; }
.gguf-picker input, .gguf-picker select { width: 100%; min-width: 0; text-overflow: ellipsis; }
</style>
