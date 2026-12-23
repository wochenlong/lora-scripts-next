<script setup lang="ts">
import { computed, onMounted, reactive } from "vue"
import { ElMessage } from "element-plus"
import { useI18n } from "vue-i18n"
import {
  chinaDownloadSources,
  defaultDownloadSources,
  resolveGithubPrefix,
  resolveHfEndpoint,
  resolvePipIndexUrl,
  resolvePytorchIndexUrl,
  resolvedDownloadSourcesPayload,
  type DownloadSourcesPrefs,
  type GithubChoice,
  type HfChoice,
  type PipChoice,
  type PytorchChoice,
} from "../engines/downloadSources"
import type { SourceCheckChannel } from "../api/downloadSources"
import { useDownloadSourcesStore } from "../stores/downloadSources"

const emit = defineEmits<{ saved: [] }>()

const { t } = useI18n()
const dsStore = useDownloadSourcesStore()
const draft = reactive<DownloadSourcesPrefs>(defaultDownloadSources())

function clonePrefs(prefs: DownloadSourcesPrefs): DownloadSourcesPrefs {
  return {
    ...prefs,
    pip: { ...prefs.pip },
    pytorch: { ...prefs.pytorch },
    huggingface: { ...prefs.huggingface },
    github: { ...prefs.github },
    proxy: { ...prefs.proxy },
  }
}

function syncDraft() {
  Object.assign(draft, clonePrefs(dsStore.prefs))
}

onMounted(async () => {
  await dsStore.ensureLoaded()
  syncDraft()
})

const pipOptions: PipChoice[] = ["auto", "official", "tsinghua", "aliyun", "douban", "custom"]
const pytorchOptions: PytorchChoice[] = ["auto", "official", "nju", "sjtu", "aliyun", "tsinghua", "bfsu", "custom"]
const hfOptions: HfChoice[] = ["auto", "official", "hf-mirror", "modelscope", "custom"]
const githubOptions: GithubChoice[] = ["auto", "official", "ghfast", "ghproxy", "custom"]

const sources = [
  { id: "pip", options: pipOptions },
  { id: "pytorch", options: pytorchOptions },
  { id: "huggingface", options: hfOptions },
  { id: "github", options: githubOptions },
] as const

const resolved = computed(() => ({
  pip: resolvePipIndexUrl(draft) || t("settings.engines.downloadSources.engineDefault"),
  pytorch: resolvePytorchIndexUrl(draft) || t("settings.engines.downloadSources.engineDefault"),
  huggingface: resolveHfEndpoint(draft) || t("settings.engines.downloadSources.engineDefault"),
  github: draft.github.choice === "auto"
    ? t("settings.engines.downloadSources.engineDefault")
    : resolveGithubPrefix(draft) || t("settings.engines.downloadSources.choices.github.official"),
}))

function onChannelChange() {
  draft.preset = "custom"
  dsStore.clearResults()
}

async function saveAdvanced() {
  await dsStore.savePrefs(clonePrefs(draft))
  void dsStore.checkAll()
  emit("saved")
  ElMessage.success(t("settings.engines.downloadSources.saved"))
}

async function reset() {
  await dsStore.savePrefs(defaultDownloadSources())
  syncDraft()
  void dsStore.checkAll()
  emit("saved")
  ElMessage.success(t("settings.engines.downloadSources.resetDone"))
}

function applyChinaPreset() {
  Object.assign(draft, chinaDownloadSources(), { proxy: draft.proxy })
  dsStore.clearResults()
}

async function checkDraft() {
  await dsStore.checkAll(resolvedDownloadSourcesPayload(draft))
}

function channelStatus(key: SourceCheckChannel) {
  return dsStore.statusFor(key)
}

function channelCheckText(key: SourceCheckChannel) {
  const result = dsStore.resultFor(key)
  if (!result) {
    return dsStore.statusFor(key) === "checking" || dsStore.presumedFail(key)
      ? t("settings.engines.downloadSources.status.checking")
      : ""
  }
  if (!result.ok) return result.error || `HTTP ${result.status ?? "?"}`
  return `${result.latency_ms ?? "?"} ms`
}

defineExpose({ reload: async () => { await dsStore.ensureLoaded(); syncDraft() } })
</script>

<template>
  <section class="settings-card ds-inline">
    <h2>{{ t("settings.engines.downloadSources.title") }}</h2>
    <div v-for="{ id, options } in sources" :key="id" class="source-row">
      <label :for="'source-' + id">{{ t(`settings.engines.downloadSources.channels.${id}`) }}</label>
      <span class="ds-check" :data-status="channelStatus(id)" aria-live="polite">{{ channelCheckText(id) }}</span>
      <select :id="'source-' + id" v-model="draft[id].choice" :title="resolved[id]" @change="onChannelChange">
        <option v-for="opt in options" :key="opt" :value="opt">{{ t(`settings.engines.downloadSources.choices.${id}.${opt}`) }}</option>
      </select>
      <input
        v-if="draft[id].choice === 'custom'"
        v-model="draft[id].customUrl"
        type="url"
        :aria-label="t(`settings.engines.downloadSources.channels.${id}`) + ' URL'"
        :placeholder="t(`settings.engines.downloadSources.placeholders.${id}`)"
        @input="onChannelChange"
      >
    </div>
    <div class="source-row">
      <label for="download-proxy">{{ t("settings.engines.downloadSources.proxy.label") }}</label>
      <input id="download-proxy" v-model="draft.proxy.url" type="url" :placeholder="t('settings.engines.downloadSources.proxy.placeholder')" @input="dsStore.clearResults()">
    </div>
    <footer class="ds-sheet-foot">
      <button type="button" @click="applyChinaPreset">{{ t("settings.engines.downloadSources.applyChina") }}</button>
      <button type="button" @click="reset">{{ t("settings.engines.downloadSources.reset") }}</button>
      <button type="button" :disabled="dsStore.checking" @click="checkDraft">
        {{ dsStore.checking ? t("settings.engines.downloadSources.checking") : t("settings.engines.downloadSources.checkAll") }}
      </button>
      <button type="button" class="primary-action" @click="saveAdvanced">{{ t("settings.engines.downloadSources.save") }}</button>
    </footer>
    <details class="source-note">
      <summary>{{ t("settings.engines.downloadSources.leadShort") }}</summary>
      <p>{{ t("settings.engines.downloadSources.proxy.hint") }}</p>
      <p>{{ t("settings.engines.downloadSources.advancedNote") }}</p>
    </details>
  </section>
</template>

<style scoped>
.settings-card.ds-inline { gap: 0; min-width: 0; }
.source-row {
  display: grid;
  grid-template-columns: minmax(110px, auto) 1fr minmax(0, 52%);
  align-items: center;
  gap: 8px 14px;
  padding: 13px 0;
  border-bottom: 1px solid var(--border);
}
.source-row label { font-size: 14px; font-weight: 500; }
.source-row input, .source-row select { grid-column: 3; min-width: 0; margin: 0; font-size: 13px; }
.source-row .ds-check { font-size: 12px; overflow-wrap: anywhere; }
.ds-inline .ds-sheet-foot { display: flex; gap: 8px; flex-wrap: wrap; padding: 18px 0; background: transparent; border: 0; }
.ds-sheet-foot button:not(.primary-action) { background: transparent; border: 0; color: var(--text-soft); cursor: pointer; padding: 6px; font-size: 13px; }
.ds-sheet-foot button:not(.primary-action):hover { color: var(--accent); }
.ds-sheet-foot button:nth-child(3) { margin-left: auto; }
.source-note { font-size: 12px; color: var(--text-soft); }
summary { cursor: pointer; }
@media(max-width: 560px) {
  .source-row { grid-template-columns: 1fr auto; padding: 9px 0; gap: 4px; }
  .source-row input, .source-row select { grid-column: 1 / -1; }
  .ds-inline .ds-sheet-foot { padding: 12px 0; display: grid; grid-template-columns: repeat(2, 1fr); }
  .ds-sheet-foot button:nth-child(3) { margin: 0; }
}
</style>
