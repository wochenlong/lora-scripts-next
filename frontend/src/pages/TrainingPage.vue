<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { useRouter } from "vue-router"
import { isMaintenanceTask } from "../utils/taskKind"
import { Plus, Clock, CopyDocument, Tickets, Download, Files, FolderChecked, RefreshLeft, Upload } from "@element-plus/icons-vue"
import { ElMessage, ElMessageBox } from "element-plus"
import { useI18n } from "vue-i18n"
import { parse, stringify } from "smol-toml"
import DynamicSchemaForm from "../components/DynamicSchemaForm.vue"
import ModelAssetsTools from "../components/ModelAssetsTools.vue"
import SectionToc from "../components/SectionToc.vue"
import { schemasApi } from "../api/schemas"
import { trainingApi, type TrainingPreset, type TrainingStart } from "../api/training"
import { applyReadonlyDefaults, cloneFormModel, cloneFormValue, createDefaultModel, hasFormValue, isFieldActive, normalizeModelForSchema, serializeModel, validateModel, type AdaptedSchema, type FormField, type FormModel } from "../schema/adapter"
import { loadTrainingSchema } from "../schema/loader"
import { buildTrainingConfig, checkTrainingConfig, hydrateImportedConfig, pickCarryOverFields, sanitizePersistedDraft } from "../training/params"
import { QWEN_VALIDATION_FIELDS, validateQwenConfig } from "../training/qwenValidation"
import { isAiToolkitSchema, isMusubiSchema, moduleForSchema, moduleForTrainType } from "../training/modules"
import { collectDatasetCheckTargets } from "../training/datasetCheck"
import { datasetsApi, type DatasetValidation, type ValidateFinding } from "../api/datasets"
import { copyText } from "../utils/clipboard"
import { useTasksStore } from "../stores/tasks"

interface HistoryRow { time: string; name?: string; value: FormModel }

const props = withDefaults(defineProps<{ title: string; area: string; schemaName: string; bare?: boolean; fieldDefaults?: FormModel; storageKey?: string; legacyStorageKey?: string }>(), { bare: false, fieldDefaults: undefined, storageKey: undefined, legacyStorageKey: undefined })
const router = useRouter()
const { t } = useI18n()
const schema = ref<AdaptedSchema>()
const model = ref<FormModel>({})
const effectiveDefaults = ref<FormModel>({})
const loading = ref(true)
const error = ref("")
const errors = ref<Record<string, string>>({})
const submitting = ref(false)
const historyOpen = ref(false)
const tasksStore = useTasksStore()
const currentRunning = computed(() => tasksStore.runningTasks.filter(task => !isMaintenanceTask(task)).at(-1))
const canSubmit = computed(() => Boolean(schema.value) && !submitting.value && !tasksStore.terminatingId && !diagnostics.value.errors.length)
let tasksTimer: number | undefined
let loadGeneration = 0
let disposed = false

function readPreviewCollapsed(): boolean {
  try {
    const parsed = JSON.parse(localStorage.getItem("ui-configs") || "{}")
    return Boolean(parsed && typeof parsed === "object" && parsed.training_preview_collapsed)
  } catch { return false }
}

function persistPreviewCollapsed(collapsed: boolean) {
  try {
    const parsed = JSON.parse(localStorage.getItem("ui-configs") || "{}")
    const configs = parsed && typeof parsed === "object" ? parsed : {}
    localStorage.setItem("ui-configs", JSON.stringify({ ...configs, training_preview_collapsed: collapsed }))
  } catch {}
}
const presetsOpen = ref(false)
const history = ref<HistoryRow[]>([])
const presets = ref<TrainingPreset[]>([])
const presetsLoading = ref(false)
const started = ref<TrainingStart>()
const previewCollapsed = ref(readPreviewCollapsed())
const importInput = ref<HTMLInputElement>()
const rawConfig = computed(() => schema.value ? serializeModel(schema.value, model.value) : {})
const output = computed(() => buildTrainingConfig(rawConfig.value, props.schemaName))
const diagnostics = computed(() => checkTrainingConfig(props.schemaName === "qwen-image-21-lora"
  ? { ...output.value, training_task: model.value.training_task } : output.value))
const outputText = computed(() => stringify(output.value))
const filteredPresets = computed(() => presets.value.filter((item) => !item.metadata.train_type || item.metadata.train_type === props.schemaName))
const tocSections = computed(() => {
  if (!schema.value) return []
  const selected = new Map<string, FormField>()
  for (const section of schema.value.sections) {
    for (const field of section.fields) {
      if (isFieldActive(field, model.value)) selected.set(field.key, field)
    }
  }
  return schema.value.sections.flatMap((section) => {
    const fields = section.fields.filter((field) => !field.hidden && selected.get(field.key) === field)
    return fields.length ? [{
      id: section.id, title: section.title, preview: fields.slice(0, 2).map((field) => field.key),
    }] : []
  })
})
const modelToolsSlot = computed(() => {
  const section = schema.value?.sections.find((item) => item.title === "训练用模型")
  return section ? `tools-${section.id}` : "tools-none"
})
const trainLogHref = computed(() => started.value ? `${started.value.train_log_path || "/train-log"}?${started.value.train_log_query || `task_id=${encodeURIComponent(started.value.task_id)}`}` : "")

function storageId() { return props.storageKey || props.schemaName }
function autosaveKey() { return `configs-${storageId()}-autosave` }
function historyKey() { return `configs-${storageId()}` }

// One-time migration: modules split from a shared schema (e.g. SD 1.5/SDXL from
// lora-master) inherit the legacy schema's drafts/history on their heir side.
function migrateLegacyStorage() {
  if (!props.legacyStorageKey || props.legacyStorageKey === storageId()) return
  for (const suffix of ["", "-autosave"]) {
    const legacyKey = `configs-${props.legacyStorageKey}${suffix}`
    const currentKey = `configs-${storageId()}${suffix}`
    const legacyValue = localStorage.getItem(legacyKey)
    if (legacyValue !== null && localStorage.getItem(currentKey) === null) {
      localStorage.setItem(currentKey, legacyValue)
    }
  }
}

function loadHistory() {
  try { history.value = JSON.parse(localStorage.getItem(historyKey()) || "[]") }
  catch { history.value = [] }
}

async function applyImportedConfig(config: FormModel, successMessage?: string) {
  if (disposed) return
  const generation = loadGeneration
  const pending = sessionStorage.getItem("mikazuki-pending-import")
  const result = await trainingApi.validateImport(props.schemaName, config)
  if (generation !== loadGeneration) return
  if (result.result === "reject") throw new Error(result.errors?.join("\n") || result.message || t("training.importMsg.reject"))
  if (result.result === "redirect" && result.target_path) {
    await ElMessageBox.confirm(result.message || t("training.importMsg.mismatchConfirm"), t("training.importMsg.mismatchTitle"), { confirmButtonText: t("training.importMsg.jump"), cancelButtonText: t("training.importMsg.cancel"), type: "warning" })
    if (generation !== loadGeneration) return
    sessionStorage.setItem("mikazuki-pending-import", JSON.stringify(result.config || config))
    // 后端 target_path 基于旧 IA（sd/sdxl 都指向 master 页），优先按 config 的
    // model_train_type 精确落到拆分后的模块，查不到再走后端路径。
    const targetModule = moduleForTrainType((result.config || config).model_train_type)
    if (targetModule) await router.push({ path: "/training", query: { model: targetModule.model, engine: targetModule.engine, target: targetModule.target } })
    else await router.push(result.target_path)
    return
  }
  const defaults = effectiveDefaults.value
  const validatedConfig = result.config || config
  const explicitKeys = new Set(Object.keys(validatedConfig))
  const importedConfig = hydrateImportedConfig(validatedConfig)
  model.value = normalizeModelForSchema(schema.value!, { ...cloneFormModel(defaults), ...importedConfig }, { explicitKeys })
  applyReadonlyDefaults(schema.value!, model.value, defaults)
  if (pending && sessionStorage.getItem("mikazuki-pending-import") === pending) {
    sessionStorage.removeItem("mikazuki-pending-import")
  }
  error.value = ""
  if (
    props.schemaName === "anima-lora-fast"
    && importedConfig.training_duration_mode !== "steps"
    && hasFormValue(importedConfig.max_train_epochs)
    && hasFormValue(importedConfig.max_train_steps)
  ) {
    ElMessage.info(t("training.importMsg.animaFastDurationConflict"))
  }
  if (result.notice) ElMessage.info(result.notice)
  ElMessage.success(successMessage ?? t("training.importMsg.imported"))
}

function readCarryOver(): FormModel {
  try {
    const parsed = JSON.parse(sessionStorage.getItem("mikazuki-carry-over") || "null")
    return parsed && typeof parsed === "object" ? parsed as FormModel : {}
  } catch { return {} }
}

function migrateQwenDraft(model: FormModel) {
  if (props.schemaName !== "qwen-image-21-lora") return
  if (model.output_name === "aki") model.output_name = "qwen-image-21-lora"
  if (model.train_data_dir === "./train/aki") model.train_data_dir = "./train/qwen-image-21"
  if (model.model_input_mode === "directory") model.model_input_mode = "model_repository"
  if (model.model_input_mode === "components") model.model_input_mode = "comfyui_files"
}

async function load() {
  const generation = ++loadGeneration
  const isCurrent = () => generation === loadGeneration
  if (hostSyncTimer) { window.clearTimeout(hostSyncTimer); hostSyncTimer = undefined }
  loading.value = true
  error.value = ""
  try {
    const loaded = await loadTrainingSchema(props.schemaName)
    if (!isCurrent()) return
    const defaults = resolveEffectiveDefaults(loaded)
    effectiveDefaults.value = cloneFormModel(defaults)
    const carry = readCarryOver()
    sessionStorage.removeItem("mikazuki-carry-over")
    const carried = pickCarryOverFields(carry, defaults, props.fieldDefaults)
    const base = { ...cloneFormModel(defaults), ...carried }
    let saved: FormModel | undefined
    try {
      const parsed = JSON.parse(localStorage.getItem(autosaveKey()) || "null")
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) saved = parsed
    } catch { /* Malformed JSON cannot be restored. */ }
    if (saved && isAiToolkitSchema(props.schemaName) && !saved.model_input_mode) {
      const result = await trainingApi.validateImport(props.schemaName, saved)
      if (!isCurrent()) return
      if (result.result !== "ok") {
        schema.value = loaded // Keep import/reset available while preserving the rejected draft.
        throw new Error(result.errors?.join("\n") || result.message || t("training.importMsg.reject"))
      }
      saved = result.config || saved
      if (result.notice) ElMessage.info(result.notice)
    }
    model.value = normalizeModelForSchema(loaded, saved ? { ...base, ...sanitizePersistedDraft(saved, defaults) } : base)
    migrateQwenDraft(model.value)
    applyReadonlyDefaults(loaded, model.value, defaults)
    const cards = await schemasApi.graphicCards()
    if (!isCurrent()) return
    if (cards.length > 1) {
      const options = cards.map((card, index) => typeof card === "object" ? (card.value ?? card.label ?? index) : card)
      const field: FormField = { key: "gpu_ids", type: "array", role: "select", description: t(props.schemaName === "moss-image-anima-lora" ? "training.diagnostics.mossSingleGpu" : "training.gpu.fieldDescription"), options, conditions: [] }
      loaded.sections.push({ id: "gpu-settings", title: t("training.gpu.sectionTitle"), fields: [field] })
    }
    schema.value = loaded
    const pending = sessionStorage.getItem("mikazuki-pending-import")
    if (pending) {
      await applyImportedConfig(JSON.parse(pending), t("training.importMsg.importedRedirect"))
      if (isCurrent() && sessionStorage.getItem("mikazuki-pending-import") === pending) {
        sessionStorage.removeItem("mikazuki-pending-import")
      }
    }
  } catch (reason) {
    if (isCurrent()) error.value = reason instanceof Error ? reason.message : t("training.schemaLoadFail")
  } finally { if (isCurrent()) loading.value = false }
}

function resolveEffectiveDefaults(loaded: AdaptedSchema) {
  const defaults = createDefaultModel(loaded)
  for (const [key, value] of Object.entries(props.fieldDefaults || {})) defaults[key] = cloneFormValue(value)
  return defaults
}

function updateModel(next: FormModel) {
  model.value = schema.value ? normalizeModelForSchema(schema.value, next) : next
}

function validate() {
  if (!schema.value) return false
  errors.value = validateModel(schema.value, model.value)
  const messages = [...Object.values(errors.value), ...diagnostics.value.errors]
  if (messages.length) { ElMessage.error(messages[0]); return false }
  if (diagnostics.value.warnings.length) ElMessage.warning(diagnostics.value.warnings[0])
  else ElMessage.success(t("training.validatePassed"))
  return true
}

const datasetCheckOpen = ref(false)
const datasetChecking = ref(false)
const datasetCheckResults = ref<{ path: string; result?: DatasetValidation; error?: string }[]>([])

function findingText(finding: ValidateFinding) {
  const params: Record<string, unknown> = { ...finding.params }
  if (Array.isArray(params.samples)) params.samples = params.samples.join(", ")
  return t(`datasetValidate.findings.${finding.code}`, params)
}

async function checkDatasets() {
  const config = output.value
  const targets = collectDatasetCheckTargets(config)
  if (!targets.length) { ElMessage.info(t("datasetValidate.noTargets")); return }
  const engine = moduleForSchema(props.schemaName)?.engine
  const caption = {
    extension: typeof config.caption_extension === "string" ? config.caption_extension : undefined,
    preferJson: config.prefer_json_caption === true,
  }
  datasetCheckOpen.value = true
  datasetChecking.value = true
  try {
    datasetCheckResults.value = await Promise.all(targets.map(async (path) => {
      try {
        return { path, result: await datasetsApi.validatePath(path, engine, caption) }
      } catch (reason) {
        return { path, error: reason instanceof Error ? reason.message : String(reason) }
      }
    }))
  } finally { datasetChecking.value = false }
}

function saveHistory() {
  const row: HistoryRow = { time: new Date().toLocaleString(), value: cloneFormModel(model.value) }
  if (typeof model.value.output_name === "string") row.name = model.value.output_name
  history.value.push(row)
  localStorage.setItem(historyKey(), JSON.stringify(history.value))
  ElMessage.success(t("training.historyDialog.saved"))
}

function deleteHistory(index: number) {
  history.value.splice(index, 1)
  localStorage.setItem(historyKey(), JSON.stringify(history.value))
}

async function openPresets() {
  presetsOpen.value = true
  if (presets.value.length) return
  presetsLoading.value = true
  try { presets.value = await trainingApi.presets() }
  catch (reason) { ElMessage.error(reason instanceof Error ? reason.message : t("training.presetsDialog.loadFail")) }
  finally { presetsLoading.value = false }
}

function applyPreset(preset: TrainingPreset) {
  model.value = normalizeModelForSchema(schema.value!, { ...model.value, ...preset.data })
  presetsOpen.value = false
  ElMessage.success(t("training.presetsDialog.applied", { name: preset.metadata.name }))
}

async function importFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ""
  if (!file) return
  try {
    const text = await file.text()
    const config = file.name.toLowerCase().endsWith(".json") ? JSON.parse(text) : parse(text)
    await applyImportedConfig(config as FormModel)
  } catch (reason) {
    if (reason !== "cancel" && reason !== "close") ElMessage.error(reason instanceof Error ? reason.message : t("training.importMsg.fail"))
  }
}

async function exportConfig() {
  if (!validate()) return
  try {
    const normalized = await trainingApi.normalizeExport(props.schemaName, output.value)
    const blob = new Blob([stringify(normalized.config)], { type: "application/toml;charset=utf-8" })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement("a")
    anchor.href = url
    anchor.download = `${String(normalized.config.output_name || props.schemaName)}.toml`
    anchor.click()
    URL.revokeObjectURL(url)
    normalized.warnings.forEach((warning) => ElMessage.warning(warning))
  } catch (reason) { ElMessage.error(reason instanceof Error ? reason.message : t("training.exportFail")) }
}

async function submit() {
  if (!validate() || submitting.value) return
  try {
    await ElMessageBox.confirm(t("training.submitConfirm.message"), t("training.submitConfirm.title"), { confirmButtonText: t("training.submitConfirm.confirm"), cancelButtonText: t("training.submitConfirm.cancel"), type: "warning" })
    submitting.value = true
    if (props.schemaName === "anima-lora-fast") {
      const preflight = await trainingApi.animaFastPreflight(output.value)
      if (!preflight.ok) throw new Error(preflight.errors?.join("\n") || t("training.submitConfirm.preflightFail"))
      preflight.warnings?.forEach((warning) => ElMessage.warning(warning))
    }
    if (isMusubiSchema(props.schemaName)) {
      const preflight = await trainingApi.musubiPreflight(output.value)
      if (!preflight.ok) throw new Error(preflight.errors?.join("\n") || t("training.submitConfirm.preflightFail"))
      preflight.warnings?.forEach((warning) => ElMessage.warning(warning))
    }
    if (isAiToolkitSchema(props.schemaName)) {
      const preflight = await trainingApi.aiToolkitPreflight(output.value)
      if (!preflight.ok) throw new Error(preflight.errors?.join("\n") || t("training.submitConfirm.preflightFail"))
      preflight.warnings?.forEach((warning) => ElMessage.warning(warning))
    }
    if (props.schemaName === "moss-image-anima-lora") {
      const preflight = await trainingApi.mossPreflight(output.value)
      if (!preflight.ok) throw new Error(preflight.errors?.join("\n") || t("training.submitConfirm.preflightFail"))
      preflight.warnings?.forEach((warning) => ElMessage.warning(warning))
    }
    if (props.schemaName === "kohaku-moss-image-lora") {
      const preflight = await trainingApi.kohakuMossPreflight(output.value)
      if (!preflight.ok) throw new Error(preflight.errors?.join("\n") || t("training.submitConfirm.preflightFail"))
      preflight.warnings?.forEach((warning) => ElMessage.warning(warning))
    }
    if (props.schemaName === "qwen-image-21-lora") {
      const preflight = await trainingApi.diffsynthPreflight(output.value)
      if (!preflight.ok) throw new Error(preflight.errors?.join("\n") || t("training.submitConfirm.preflightFail"))
    }
    started.value = await trainingApi.run(output.value)
    tasksStore.markAttention()
    await tasksStore.refresh({ silent: true })
    saveHistory()
    ElMessage.success(t(started.value.queued ? "training.submitConfirm.queued" : "training.submitConfirm.started", { id: started.value.task_id }))
    if (started.value.output_name_renamed) {
      ElMessage.warning(t("training.submitConfirm.renamed", { from: started.value.output_name_renamed.from, to: started.value.output_name_renamed.to }))
    }
  } catch (reason) {
    if (reason !== "cancel" && reason !== "close") ElMessage.error(reason instanceof Error ? reason.message : t("training.submitConfirm.fail"))
  } finally { submitting.value = false }
}

async function resetConfig() {
  if (!schema.value) return
  const generation = loadGeneration
  try {
    await ElMessageBox.confirm(t("training.actions.resetConfirm"), t("training.resetDialog.title"), { confirmButtonText: t("training.actions.reset"), cancelButtonText: t("training.resetDialog.cancel"), type: "warning" })
  } catch { return }
  if (generation !== loadGeneration) return
  localStorage.removeItem(autosaveKey())
  sessionStorage.removeItem("mikazuki-pending-import")
  model.value = normalizeModelForSchema(schema.value, effectiveDefaults.value)
  applyReadonlyDefaults(schema.value, model.value, effectiveDefaults.value)
  error.value = ""
  ElMessage.success(t("training.actions.resetDone"))
}

function resetField(key: string) {
  if (!schema.value) return
  const next = { ...model.value, [key]: cloneFormValue(effectiveDefaults.value[key]) }
  applyReadonlyDefaults(schema.value, next, effectiveDefaults.value)
  model.value = normalizeModelForSchema(schema.value, next)
  errors.value = validateModel(schema.value, model.value)
}

async function applyHistory(row: FormModel) {
  if (!schema.value) return
  if (isAiToolkitSchema(props.schemaName)) {
    try {
      await applyImportedConfig(row)
      historyOpen.value = false
    } catch (reason) { ElMessage.error(reason instanceof Error ? reason.message : t("training.importMsg.reject")) }
    return
  }
  const defaults = effectiveDefaults.value
  model.value = normalizeModelForSchema(schema.value, { ...cloneFormModel(defaults), ...sanitizePersistedDraft(row, defaults) })
  applyReadonlyDefaults(schema.value, model.value, defaults)
  historyOpen.value = false
}

async function pasteToml() {
  const generation = loadGeneration
  try {
    const { value } = await ElMessageBox.prompt(t("training.preview.pasteHint"), t("training.preview.paste"), {
      inputType: "textarea",
      confirmButtonText: t("training.preview.apply"),
      cancelButtonText: t("training.importMsg.cancel"),
      inputValidator: (text) => {
        try {
          if (Object.keys(parse(text)).length) return true
        } catch { /* Keep the text available for correction. */ }
        return t("training.preview.invalid")
      },
    })
    if (generation === loadGeneration) await applyImportedConfig(parse(value) as FormModel)
  } catch (reason) {
    if (reason !== "cancel" && reason !== "close") ElMessage.error(reason instanceof Error ? reason.message : t("training.importMsg.fail"))
  }
}

async function copyToml() {
  try {
    await copyText(outputText.value)
    ElMessage.success(t("training.preview.copied"))
  } catch { ElMessage.error(t("training.preview.copyFail")) }
}

function openImport() { importInput.value?.click() }

async function stopTraining() {
  const task = currentRunning.value
  if (!task) return
  try {
    await ElMessageBox.confirm(t("tasks.terminate.confirm", { id: task.id }), t("tasks.terminate.title"), { confirmButtonText: t("tasks.terminate.confirmButton"), cancelButtonText: t("tasks.terminate.cancel"), type: "warning" })
    if (currentRunning.value?.id !== task.id || tasksStore.terminatingId) return
    await tasksStore.terminate(task.id)
    ElMessage.success(t("tasks.terminate.success"))
  } catch (reason) {
    if (reason !== "cancel" && reason !== "close") ElMessage.error(reason instanceof Error ? reason.message : t("tasks.terminate.fail"))
  }
}

// Mirror the current form to the host so the agent side (training_config_current
// host tool) can read the paths the user already filled in. Debounced; silent.
let hostSyncTimer: number | undefined
function currentForm() { return schema.value ? rawConfig.value : model.value }
function pushParamsToHost() {
  void trainingApi.saveParams(props.schemaName, currentForm()).catch(() => {})
}
function scheduleHostSync() {
  if (hostSyncTimer) window.clearTimeout(hostSyncTimer)
  hostSyncTimer = window.setTimeout(() => { hostSyncTimer = undefined; pushParamsToHost() }, 800)
}

watch(() => props.schemaName, () => { started.value = undefined; loadHistory(); load() })
watch(model, (value) => {
  if (loading.value || error.value) return
  localStorage.setItem(autosaveKey(), JSON.stringify(value))
  scheduleHostSync()
  if (props.schemaName === "qwen-image-21-lora") {
    for (const key of QWEN_VALIDATION_FIELDS) delete errors.value[key]
    Object.assign(errors.value, validateQwenConfig(value))
  }
}, { deep: true })
watch(previewCollapsed, (value) => persistPreviewCollapsed(value))
onMounted(() => { migrateLegacyStorage(); loadHistory(); load(); tasksStore.refresh(); tasksTimer = window.setInterval(() => tasksStore.refresh({ silent: true }), 2000) })
onBeforeUnmount(() => {
  disposed = true
  ++loadGeneration
  window.clearInterval(tasksTimer)
  if (hostSyncTimer) { window.clearTimeout(hostSyncTimer); hostSyncTimer = undefined }
  if (loading.value || error.value) return
  localStorage.setItem(autosaveKey(), JSON.stringify(model.value))
  sessionStorage.setItem("mikazuki-carry-over", JSON.stringify(model.value))
  pushParamsToHost()
})
</script>

<template>
  <div class="training-layout schema-training-layout" :class="{ bare, 'preview-docked': previewCollapsed }">
    <section class="form-canvas" :class="{ 'with-schema-toc': tocSections.length > 1 }">
      <div class="schema-form-shell" :class="{ 'has-toc': tocSections.length > 1 }">
        <SectionToc v-if="tocSections.length > 1" :sections="tocSections" />
        <div class="schema-form-binder">
          <div v-if="!bare" class="section-heading"><span>{{ area }}</span><h1>{{ title }}</h1><p>{{ t("training.intro") }}</p></div>
          <input ref="importInput" class="visually-hidden" type="file" accept=".toml,.json" :disabled="loading" @change="importFile">
          <slot name="form-top" />
          <div v-if="schemaName === 'qwen-image-21-lora' && schema && !loading" class="qwen-training-mode" data-testid="qwen-training-mode">
            <strong>训练模式</strong>
            <div class="qwen-training-mode-options segmented" role="group" aria-label="Qwen-Image 2.1 训练模式">
              <button :class="{ active: model.training_task !== 'image-edit' }" :aria-pressed="model.training_task !== 'image-edit'" :disabled="submitting" @click="model.training_task = 'text-to-image'">文生图 T2I</button>
              <button :class="{ active: model.training_task === 'image-edit' }" :aria-pressed="model.training_task === 'image-edit'" :disabled="submitting" @click="model.training_task = 'image-edit'">Edit 图像编辑</button>
            </div>
            <p v-if="model.training_task === 'image-edit'">实验性 Edit：目标图是编辑后的结果，TXT 填写编辑指令；另选参考图目录或在元数据填写 edit_image。Edit 当前 batch size 须为 1，支持梯度累积。</p>
          </div>
          <div v-if="loading" class="schema-state"><strong>{{ t("training.loadingSchema") }}</strong><span>{{ t("training.loadingSchemaHint") }}</span></div>
          <div v-else-if="error" class="schema-state schema-error"><strong>{{ t("training.schemaError") }}</strong><span>{{ error }}</span><button @click="load">{{ t("training.retry") }}</button></div>
          <DynamicSchemaForm v-else-if="schema" :model-value="model" :schema="schema" :errors="errors" :effective-defaults="effectiveDefaults" @update:model-value="updateModel" @reset-field="resetField">
        <template #[modelToolsSlot]>
          <ModelAssetsTools v-if="schemaName !== 'qwen-image-21-lora' && !schemaName.startsWith('moss-image-') && schemaName !== 'kohaku-moss-image-lora' && !isAiToolkitSchema(schemaName)" :schema-name="schemaName" :model="model" />
        </template>
      </DynamicSchemaForm>
        </div>
      </div>
    </section>
    <aside class="control-panel" :class="{ collapsed: previewCollapsed }">
      <div class="panel-rail">
        <button type="button" class="rail-handle" :title="t('training.preview.expand')" :aria-label="t('training.preview.expand')" @click="previewCollapsed = false">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3" /><path d="M15 4v16" /></svg>
          <span v-if="diagnostics.errors.length || diagnostics.warnings.length" class="rail-alert" :class="{ error: diagnostics.errors.length > 0 }"></span>
        </button>
        <button v-if="currentRunning" class="danger-action rail-stop" :disabled="submitting || !!tasksStore.terminatingId" @click="stopTraining">
          {{ tasksStore.terminatingId ? t("tasks.detail.stopping") : t("training.railStop") }}
        </button>
        <button v-else class="primary-action rail-submit" :disabled="!canSubmit" @click="submit">
          {{ submitting ? t("training.railSubmitting") : t("training.railStart") }}
        </button>
      </div>
      <div class="panel-full">
        <div v-if="!bare" class="panel-copy"><span class="eyebrow">TRAINING CONTROL</span><h2>{{ title }}</h2><p>{{ t("training.panelHint") }}</p></div>
        <div v-if="diagnostics.errors.length || diagnostics.warnings.length" class="param-diagnostics"><p v-for="item in diagnostics.errors" :key="item" class="error">{{ item }}</p><p v-for="item in diagnostics.warnings" :key="item">{{ item }}</p></div>
        <div v-if="started" class="started-task"><strong>{{ t("training.startedTask") }}</strong><code>{{ started.task_id }}</code><a :href="trainLogHref" target="_blank" rel="noreferrer">{{ t("training.openLog") }}</a><RouterLink to="/tasks">{{ t("training.viewTasks") }}</RouterLink></div>
        <section class="preview-panel">
          <header>
            <span>{{ t("training.preview.panelTitle") }}</span>
            <span class="preview-actions">
              <button type="button" :title="t('training.preview.copy')" :aria-label="t('training.preview.copy')" @click="copyToml">
                <el-icon :size="16"><CopyDocument /></el-icon>
              </button>
              <button type="button" :title="t('training.preview.paste')" :aria-label="t('training.preview.paste')" @click="pasteToml">
                <el-icon :size="16"><Tickets /></el-icon>
              </button>
              <button type="button" :title="t('training.toolbar.export')" :aria-label="t('training.toolbar.export')" @click="exportConfig">
                <el-icon :size="16"><Download /></el-icon>
              </button>
              <button type="button" class="preview-collapse" :title="t('training.preview.collapse')" :aria-label="t('training.preview.collapse')" @click="previewCollapsed = true">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3" /><path d="M15 4v16" /></svg>
              </button>
            </span>
          </header>
          <pre>{{ outputText }}</pre>
        </section>
        <div class="panel-actions">
          <button type="button" :title="t('training.toolbar.presets')" :aria-label="t('training.toolbar.presets')" @click="openPresets">
            <el-icon :size="17"><Files /></el-icon>
          </button>
          <button type="button" :title="t('training.toolbar.save')" :aria-label="t('training.toolbar.save')" @click="saveHistory">
            <el-icon :size="17"><FolderChecked /></el-icon>
          </button>
          <button type="button" :title="t('training.toolbar.import')" :aria-label="t('training.toolbar.import')" @click="openImport">
            <el-icon :size="17"><Upload /></el-icon>
          </button>
          <button type="button" :title="t('training.toolbar.history')" :aria-label="t('training.toolbar.history')" @click="historyOpen = true">
            <el-icon :size="17"><Clock /></el-icon>
          </button>
          <button type="button" :title="t('training.toolbar.reset')" :aria-label="t('training.toolbar.reset')" @click="resetConfig">
            <el-icon :size="17"><RefreshLeft /></el-icon>
          </button>
        </div>
        <div class="training-checks">
          <button class="schema-validate" :title="t('training.validateHint')" :aria-description="t('training.validateHint')" :disabled="!schema" @click="validate">{{ t("training.validate") }}</button>
          <button class="schema-validate" :title="t('datasetValidate.hint')" :aria-description="t('datasetValidate.hint')" :disabled="!schema || datasetChecking" @click="checkDatasets">{{ datasetChecking ? t("datasetValidate.checking") : t("datasetValidate.button") }}</button>
        </div>
        <div class="submit-row">
          <button v-if="currentRunning" class="stop-training" :disabled="submitting || !!tasksStore.terminatingId" @click="stopTraining">
            <i aria-hidden="true" />{{ tasksStore.terminatingId ? t("tasks.detail.stopping") : t("training.stop") }}
          </button>
          <button v-else class="train-submit" :disabled="!canSubmit" @click="submit">
            <i aria-hidden="true" />{{ submitting ? t("training.submitting") : t("training.start") }}
          </button>
          <button v-if="currentRunning" class="queue-submit" :title="t('training.enqueue')" :aria-label="t('training.enqueue')" :disabled="!canSubmit" @click="submit">
            <el-icon :size="18"><Plus /></el-icon>
          </button>
        </div>
      </div>
    </aside>
  </div>

  <el-dialog v-model="datasetCheckOpen" :title="t('datasetValidate.title')" width="min(680px, 92vw)">
    <div v-loading="datasetChecking" class="dataset-check-list">
      <article v-for="item in datasetCheckResults" :key="item.path" class="dataset-check-item">
        <code class="dataset-check-path">{{ item.path }}</code>
        <p v-if="item.error" class="dataset-check-finding error">{{ item.error }}</p>
        <template v-else-if="item.result">
          <p v-if="item.result.stats" class="dataset-check-stats">{{ t("datasetValidate.stats", item.result.stats) }}</p>
          <p v-for="(finding, index) in item.result.findings" :key="index" class="dataset-check-finding" :class="finding.level">{{ findingText(finding) }}</p>
          <p v-if="item.result.exists && !item.result.findings.length" class="dataset-check-finding info">{{ t("datasetValidate.ok") }}</p>
        </template>
      </article>
    </div>
  </el-dialog>
  <el-dialog v-model="historyOpen" :title="t('training.historyDialog.title')" width="min(760px, 92vw)"><div class="config-list"><article v-for="(row, index) in history" :key="`${row.time}-${index}`"><div><strong>{{ row.name || t('training.historyDialog.unnamed') }}</strong><span>{{ row.time }}</span></div><button @click="applyHistory(row.value)">{{ t("training.historyDialog.use") }}</button><button class="danger" @click="deleteHistory(index)">{{ t("training.historyDialog.delete") }}</button></article><p v-if="!history.length">{{ t("training.historyDialog.empty") }}</p></div></el-dialog>
  <el-dialog v-model="presetsOpen" :title="t('training.presetsDialog.title')" width="min(760px, 92vw)"><div v-loading="presetsLoading" class="config-list"><article v-for="preset in filteredPresets" :key="preset.metadata.name"><div><strong>{{ preset.metadata.name }}</strong><span>{{ preset.metadata.description || `${preset.metadata.author || ''} ${preset.metadata.version || ''}` }}</span></div><button @click="applyPreset(preset)">{{ t("training.presetsDialog.apply") }}</button></article><p v-if="!presetsLoading && !filteredPresets.length">{{ t("training.presetsDialog.empty") }}</p></div></el-dialog>
</template>
