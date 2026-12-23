<script setup lang="ts">
import { computed, nextTick, onActivated, onBeforeUnmount, onDeactivated, onMounted, reactive, ref, watch } from "vue"
import { ElMessage, ElMessageBox, ElSelect, ElOption, ElOptionGroup } from "element-plus"
import { Setting, Close, RefreshLeft, Clock, UploadFilled, CopyDocument } from "@element-plus/icons-vue"
import { storeToRefs } from "pinia"
import { useI18n } from "vue-i18n"
import { useRoute } from "vue-router"
import { useTaggerStore } from "../stores/tagger"
import { llmApi, type CaptionPromptPreset } from "../api/llm"
import { taggerApi, tagJobRequest, type CaptionJobRequest, type TaggerModel, type TaggerRequest, type CaptionRollbackResult } from "../api/tagger"
import { copyText } from "../utils/clipboard"
import { schemasApi } from "../api/schemas"
import LlmSettingsDialog from "../components/LlmSettingsDialog.vue"
import CaptionBatchView from "../components/CaptionBatchView.vue"
import CaptionJobProgress from "../components/CaptionJobProgress.vue"
import CaptionPromptEditor from "../components/CaptionPromptEditor.vue"
import ManagedDatasetPicker from "../components/dataset/ManagedDatasetPicker.vue"
import { useLlmProfiles } from "../composables/useLlmProfiles"
import { useTaggerJob } from "../composables/useTaggerJob"
import { builtinCaptionPreset, captionBuiltins, englishCaptionPrompt } from "../dataset/captionPrompts"
import { presetForTask, TAGGER_TASKS, type TaggerTask } from "../tagger/presets"

const taggerTask = ref<TaggerTask>("general")
const generalPreset = presetForTask("general")
const form = reactive<TaggerRequest>({ path: "", interrogator_model: generalPreset.model, threshold: generalPreset.threshold, character_threshold: generalPreset.characterThreshold, add_rating_tag: false, add_model_tag: false, additional_tags: "", exclude_tags: "", escape_tag: true, batch_input_recursive: true, batch_output_action_on_conflict: "copy", replace_underscore: true, replace_underscore_excludes: "0_0, (o)_(o), +_+, +_-, ._., <o>_<o>, <|>_<|>, =_=, >_<, 3_3, 6_9, >_o, @_@, ^_^, o_o, u_u, x_x, |_|, ||_||" })
const defaultUnderscoreExcludes = form.replace_underscore_excludes
const captionForm = reactive<CaptionJobRequest>({ path: "", mode: "natural", recursive: true, profile_id: undefined, prompt: englishCaptionPrompt, language: "en", conflict_action: "ignore", max_tokens: 1024, temperature: 0.7, concurrency: 3 })
form.batch_output_action_on_conflict = "ignore"
const runtime = ref<"local" | "api">("local")
const catalog = ref<TaggerModel[]>([])
const selectedModelId = ref(generalPreset.model)
const modelManual = computed(() => selectedModelId.value !== presetForTask(taggerTask.value).model)
const selectedModel = computed(() => catalog.value.find(model => model.id === selectedModelId.value))
const method = ref<"tag" | "natural">("tag")
const mode = computed(() => method.value)
const parametersOpen = ref(false)
const historyOpen = ref(false)
const settingsPanel = ref<HTMLElement>()
const historyPanel = ref<HTMLElement>()
let panelTrigger: HTMLElement | null = null
watch([parametersOpen, historyOpen], async ([settings, history]) => {
  if (settings || history) {
    panelTrigger = document.activeElement instanceof HTMLElement ? document.activeElement : null
    await nextTick()
    const panel = history ? historyPanel.value : settingsPanel.value
    panel?.querySelector("button")?.focus()
  } else {
    await nextTick()
    panelTrigger?.focus()
    panelTrigger = null
  }
})

function changeQuickPreset(event: Event) {
  const select = event.target as HTMLSelectElement
  const next = select.value
  select.value = captionTask.value ? presetId.value : ""
  void selectPreset(next)
}
const availableModels = computed(() => catalog.value.filter(model => model.runtime === runtime.value && model.output === mode.value && (model.output === "tag" || model.capabilities.includes("vision"))))
const modelGroups = computed(() => [...new Set(availableModels.value.map(model => model.family))].map(name => ({ name, models: availableModels.value.filter(model => model.family === name) })))
const apiAvailable = computed(() => mode.value === "natural" && catalog.value.some(model => model.runtime === "api" && model.output === "natural" && model.capabilities.includes("vision") && model.ready))
const controlsLocked = computed(() => catalogLoading.value || busy.value || captionBusy.value || previewBusy.value || presetSaving.value)
const presetLanguageSupported = computed(() => selectedModel.value?.languages.includes(captionForm.language) || selectedModel.value?.languages.includes("*"))
const modelReady = computed(() => selectedModel.value?.output === mode.value && selectedModel.value.ready
  && (mode.value === "tag" || (selectedModel.value.capabilities.includes("vision") && presetLanguageSupported.value)))
const catalogLoading = ref(false)
type PromptState = Pick<CaptionJobRequest, "prompt" | "language" | "max_caption_length"> & { system_prompt: string; name: string }
const modelDrafts = new Map<string, { tag: TaggerRequest; caption: CaptionJobRequest; presetId: string; presetName: string; systemPrompt: string; committed: PromptState }>()
const store = useTaggerStore()
const { status, error, submitting, busy } = storeToRefs(store)
const { t, locale } = useI18n()
const route = useRoute()
const llmProfiles = useLlmProfiles("vision", computed(() => captionForm.language))
const captionJob = useTaggerJob()
const captionStatus = captionJob.status
const captionError = captionJob.error
const captionSubmitting = captionJob.submitting
const captionBusy = captionJob.busy
const batchId = ref<string | null>(null)
const showBatch = computed(() => Boolean(captionStatus.value.job_id && captionStatus.value.total &&
  (captionBusy.value || batchId.value === captionStatus.value.job_id)))
watch([() => captionStatus.value.job_id, captionBusy], ([id, running]) => {
  if (running) batchId.value = id
})
watch([mode, () => form.path], () => {
  if (!captionBusy.value) batchId.value = null
})
const historyJobId = ref("")
const maintenanceBusy = ref(false)
const maintenanceResult = ref<CaptionRollbackResult | null>(null)

async function maintainHistory(action: "rollback" | "delete") {
  const jobId = captionJob.report.value?.job_id
  if (!jobId || maintenanceBusy.value || captionBusy.value) return
  try {
    await ElMessageBox.confirm(t(action === "rollback" ? "tagger.caption.rollbackConfirm" : "tagger.caption.deleteHistoryConfirm"), { type: "warning" })
  } catch { return }
  maintenanceBusy.value = true
  maintenanceResult.value = null
  try {
    if (action === "rollback") {
      maintenanceResult.value = await taggerApi.captionRollback(jobId)
      await captionJob.loadReport(jobId)
    } else {
      await taggerApi.captionDeleteHistory(jobId)
      captionJob.report.value = null
      historyJobId.value = ""
    }
    await captionJob.loadHistory()
    await captionJob.refresh()
  } catch (caught) {
    ElMessage.error(caught instanceof Error ? caught.message : t("tagger.caption.maintenanceFailed"))
  } finally { maintenanceBusy.value = false }
}
const previewFile = ref<File>()
const thumbnail = ref("")
const previewResult = ref("")
const profileEditorOpen = ref(false)
const previewBusy = ref(false)
const presetId = ref(captionBuiltins[0].id)
const presetSaving = ref(false)
const captionPresets = ref<CaptionPromptPreset[]>([])
const presetRevision = ref("")
const defaultPresetId = ref<string | null>(null)
const legacyImported = ref(false)
const legacyPresetCount = computed(() => legacyImported.value ? 0 : llmProfiles.config.value.prompt_presets.length)
const defaultPrompt = captionForm.prompt
const builtinPresets = [...captionBuiltins]
for (const task of ["character", "style"] as const) {
  for (const base of captionBuiltins) {
    const focus = base.language === "zh-CN"
      ? task === "character"
        ? "重点描述主体的可见特征、发型、服装、配饰、表情和姿势，简述背景，不猜测身份。"
        : "重点描述画面媒介、线条、质感、配色、光影和构图，简述主体，不写角色名。"
      : task === "character"
      ? "Focus on the visible subject, distinctive features, hair, clothing, accessories, expression and pose. Do not infer identity. Keep background details secondary."
      : "Focus on the visual medium, linework, texture, palette, lighting and composition. Avoid character names and minimize subject-specific details."
    builtinPresets.push({ ...base, id: task + "-" + base.id,
      template: base.template + "\n" + focus, revision: task + "-" + base.revision })
  }
}
const captionTask = computed(() => {
  const selected = builtinPresets.find(item => item.id === presetId.value)
  if (!selected || selected.template !== captionForm.prompt || selected.system_prompt !== selectedSystemPrompt.value) return null
  return selected.id.startsWith("character-") ? "character" : selected.id.startsWith("style-") ? "style" : "general"
})
function purposeId(task: TaggerTask, baseId: string) {
  return task === "general" ? baseId : task + "-" + baseId
}
function chooseCaptionTask(task: TaggerTask) {
  const base = builtinCaptionPreset(captionForm.language, presetId.value.endsWith("-brief") ? "brief" : "detailed")
  void selectPreset(purposeId(task, base.id))
}
const quickPresets = computed(() => {
  const languages = new Intl.DisplayNames([locale.value], { type: "language" })
  return captionBuiltins.map(({ id, language }) => ({
    id: purposeId(captionTask.value || "general", id),
    name: [languages.of(language), t(id.endsWith("-brief") ? "tagger.workspace.brief" : "tagger.workspace.detailed")].join(" · "),
  }))
})
const editorPresets = computed(() => {
  const languages = new Intl.DisplayNames([locale.value], { type: "language" })
  return builtinPresets.map(preset => {
    const task = preset.id.startsWith("character-") ? "character" : preset.id.startsWith("style-") ? "style" : "general"
    const length = t(preset.id.endsWith("-brief") ? "tagger.workspace.brief" : "tagger.workspace.detailed")
    return { ...preset, name: [t("tagger.workspace.tasks." + task), languages.of(preset.language), length].join(" · ") }
  })
})
const presetName = ref(editorPresets.value[0].name)
const captionDetail = computed(() => {
  const builtin = builtinPresets.find(preset => preset.template === captionForm.prompt && preset.system_prompt === selectedSystemPrompt.value && preset.language === captionForm.language)
  return builtin ? (builtin.id.endsWith("-brief") ? "brief" : "detailed") : "custom"
})
const selectedSystemPrompt = ref(builtinPresets[0].system_prompt || "")
captionForm.max_caption_length = 2000
const committedPrompt = ref<PromptState>({ prompt: captionForm.prompt, language: captionForm.language, max_caption_length: captionForm.max_caption_length, system_prompt: selectedSystemPrompt.value, name: presetName.value })
let timer: number | undefined

const downloadPercent = computed(() => status.value.download.percent || (status.value.download.total ? Math.round(status.value.download.current / status.value.download.total * 100) : 0))

watch([() => status.value.phase, () => captionStatus.value.phase, () => status.value.updated_at] as const, async ([tagPhase, captionPhase, updatedAt], [previousTagPhase, previousCaptionPhase, previousUpdatedAt]) => {
  const active = ["downloading", "tagging", "captioning", "pending", "cancelling"]
  const wasActive = [previousTagPhase, previousCaptionPhase].some(phase => active.includes(phase))
  const completedBetweenPolls = ["done", "error"].includes(tagPhase) && updatedAt !== previousUpdatedAt
  if ([tagPhase, captionPhase].some(phase => active.includes(phase)) || (!wasActive && !completedBetweenPolls)) return
  const generation = refreshGeneration
  try {
    const document = await taggerApi.models()
    if (generation === refreshGeneration) catalog.value = document.models
  } catch { /* Status remains usable when catalog refresh is unavailable. */ }
})

function selectModel(identifier: string) {
  const next = catalog.value.find(model => model.id === identifier)
  if (!next) return
  modelDrafts.set(selectedModelId.value, { tag: { ...form }, caption: { ...captionForm }, presetId: presetId.value, presetName: presetName.value, systemPrompt: selectedSystemPrompt.value, committed: { ...committedPrompt.value } })
  const path = form.path
  const draft = modelDrafts.get(identifier)
  if (draft) {
    if (next.output === "tag") Object.assign(form, draft.tag, { path })
    else {
      Object.assign(captionForm, draft.caption, { path })
      presetId.value = draft.presetId
      presetName.value = draft.presetName
      selectedSystemPrompt.value = draft.systemPrompt
      committedPrompt.value = { ...draft.committed }
    }
  }
  selectedModelId.value = identifier
  method.value = next.output
  runtime.value = next.runtime
  if (next.output === "tag") form.interrogator_model = next.id
  else captionForm.profile_id = next.profile_id || undefined
  previewResult.value = ""
}

function preferredCaption(model: TaggerModel) {
  return model.output === "natural" && model.profile_id && model.profile_id === llmProfiles.config.value.routes?.caption
}

function selectRuntime(next: "local" | "api") {
  if (next === "api" && !apiAvailable.value) return
  const selected = catalog.value.find(model => model.runtime === next && model.output === mode.value && model.id === selectedModelId.value)
    || catalog.value.find(model => model.runtime === next && model.output === mode.value && preferredCaption(model))
    || catalog.value.find(model => model.runtime === next && model.output === mode.value && model.ready)
    || catalog.value.find(model => model.runtime === next && model.output === mode.value)
  if (selected) selectModel(selected.id)
}

function selectMethod(next: "tag" | "natural") {
  if (controlsLocked.value || next === mode.value) return
  const candidates = catalog.value.filter(model => model.output === next && (next === "tag" || model.capabilities.includes("vision")))
  const selected = (next === "tag" ? candidates.find(model => model.id === form.interrogator_model) : candidates.find(preferredCaption))
    || candidates.find(model => model.runtime === "api" && model.ready)
    || candidates.find(model => model.runtime === "local" && model.ready)
    || candidates.find(model => model.runtime === "api") || candidates[0]
  if (selected) selectModel(selected.id)
  else {
    // Enter the workflow before a model is installed so its management entry
    // remains reachable; the generation controls still require a ready model.
    modelDrafts.set(selectedModelId.value, { tag: { ...form }, caption: { ...captionForm }, presetId: presetId.value, presetName: presetName.value, systemPrompt: selectedSystemPrompt.value, committed: { ...committedPrompt.value } })
    method.value = next
    selectedModelId.value = ""
    captionForm.profile_id = undefined
    runtime.value = next === "natural" ? "api" : "local"
    previewResult.value = ""
  }
}

function availabilityLabel(model: TaggerModel) {
  if (status.value.model === model.id && status.value.phase === "downloading") return t("tagger.downloadMeter")
  if (model.output === "tag") return t(model.downloaded ? "tagger.workspace.downloaded" : "tagger.workspace.toDownload")
  return t(model.ready ? "tagger.models.ready" : model.downloaded ? "tagger.models.downloaded" : "tagger.models.notReady")
}

function applyTaggerTask(task: TaggerTask) {
  if (controlsLocked.value) return
  taggerTask.value = task
  const preset = presetForTask(task)
  selectModel(preset.model)
  form.threshold = preset.threshold
  form.character_threshold = preset.characterThreshold
}

function restoreParameters() {
  if (mode.value === "natural") {
    captionForm.max_caption_length = 2000
    captionForm.max_tokens = 1024
    captionForm.temperature = 0.7
    captionForm.concurrency = 3
    captionForm.conflict_action = "ignore"
    captionForm.recursive = true
    // A custom prompt is restored only through the editor's explicit controls.
    return
  }
  applyTaggerTask(taggerTask.value)
  const preset = presetForTask(taggerTask.value)
  Object.assign(form, { threshold: preset.threshold, character_threshold: preset.characterThreshold, additional_tags: "", exclude_tags: "",
    batch_output_action_on_conflict: "ignore", batch_input_recursive: true, replace_underscore: true,
    escape_tag: true, replace_underscore_excludes: defaultUnderscoreExcludes, add_rating_tag: false, add_model_tag: false })
}

async function selectPreset(identifier: string) {
  if (captionForm.prompt !== committedPrompt.value.prompt || captionForm.language !== committedPrompt.value.language || captionForm.max_caption_length !== committedPrompt.value.max_caption_length || selectedSystemPrompt.value !== committedPrompt.value.system_prompt || presetName.value !== committedPrompt.value.name) {
    try {
      await ElMessageBox.confirm(t("tagger.caption.unsavedPrompt"), { confirmButtonText: t("tagger.caption.discardChanges"), cancelButtonText: t("tagger.caption.keepEditing"), type: "warning" })
    } catch { return }
  }
  previewResult.value = ""
  presetId.value = identifier
  const preset = [...editorPresets.value, ...captionPresets.value].find(item => item.id === identifier)
  if (!preset?.template || !preset.language) return
  captionForm.prompt = preset.template
  captionForm.language = preset.language
  captionForm.max_caption_length = preset.max_length || 2000
  presetName.value = preset.name || ""
  selectedSystemPrompt.value = preset.system_prompt || ""
  committedPrompt.value = { prompt: preset.template, language: preset.language, max_caption_length: captionForm.max_caption_length, system_prompt: selectedSystemPrompt.value, name: presetName.value }
}

function restorePrompt() {
  const saved = committedPrompt.value
  Object.assign(captionForm, { prompt: saved.prompt, language: saved.language, max_caption_length: saved.max_caption_length })
  selectedSystemPrompt.value = saved.system_prompt
  presetName.value = saved.name
}

async function refreshPromptPresets() {
  if (presetSaving.value) return
  presetSaving.value = true
  try {
    const saved = await llmApi.promptPresets()
    captionPresets.value = saved.presets
    presetRevision.value = saved.revision
    defaultPresetId.value = saved.settings.default_caption_preset_id || null
    legacyImported.value = saved.settings.legacy_imported === true
  } catch (caught) {
    ElMessage.error(caught instanceof Error ? caught.message : String(caught))
  } finally { presetSaving.value = false }
}

async function importLegacyPresets() {
  if (presetSaving.value) return
  try { await ElMessageBox.confirm(t('tagger.caption.importLegacyConfirm'), { type: "warning" }) }
  catch { return }
  presetSaving.value = true
  try {
    const saved = await llmApi.importLegacyPromptPresets(presetRevision.value)
    captionPresets.value = saved.presets
    presetRevision.value = saved.revision
    defaultPresetId.value = saved.settings.default_caption_preset_id || null
    legacyImported.value = saved.settings.legacy_imported === true
    ElMessage.success(t('tagger.caption.legacyImported'))
  } catch (caught) {
    ElMessage.error(caught instanceof Error ? caught.message : String(caught))
  } finally { presetSaving.value = false }
}

async function savePreset(remove = false, saveAs = false) {
  if (!remove && !validCaptionLimit()) return ElMessage.error(t("tagger.caption.maxLengthRequired"))
  if (!remove && (!presetName.value.trim() || !captionForm.prompt.trim())) return ElMessage.error(t("tagger.caption.presetRequired"))
  presetSaving.value = true
  try {
    const identifier = (!saveAs && captionPresets.value.some(item => item.id === presetId.value) ? presetId.value : "") || `caption-${Date.now()}`
    const presets = captionPresets.value.filter(item => item.id !== identifier)
    if (!remove) presets.push({ id: identifier, kind: "caption_prompt", name: presetName.value.trim(), template: captionForm.prompt, system_prompt: selectedSystemPrompt.value, output_format: "plain_text", language: captionForm.language, max_length: captionForm.max_caption_length || 2000, model_capabilities: ["vision", "caption"], revision: "" })
    const saved = await llmApi.savePromptPresets({ presets, settings: { default_caption_preset_id: remove ? (defaultPresetId.value === identifier ? null : defaultPresetId.value) : identifier }, revision: presetRevision.value })
    captionPresets.value = saved.presets
    presetRevision.value = saved.revision
    defaultPresetId.value = saved.settings.default_caption_preset_id || null
    presetId.value = remove ? "" : identifier
    const savedPreset = saved.presets.find(item => item.id === identifier)
    if (savedPreset) committedPrompt.value = { prompt: savedPreset.template, language: savedPreset.language, max_caption_length: savedPreset.max_length, system_prompt: savedPreset.system_prompt || "", name: savedPreset.name }
    ElMessage.success(t("tagger.caption.presetSaved"))
  } catch (caught) {
    ElMessage.error(caught instanceof Error ? caught.message : String(caught))
  } finally {
    presetSaving.value = false
  }
}

async function loadLlmProfiles() {
  const previous = llmProfiles.config.value.routes?.caption
  const revision = refreshGeneration
  await llmProfiles.load()
  if (llmProfiles.error.value) { captionError.value = llmProfiles.error.value; return }
  try {
    const promptDocument = await llmApi.promptPresets()
    if (revision === refreshGeneration) {
      captionPresets.value = promptDocument.presets
      presetRevision.value = promptDocument.revision
      defaultPresetId.value = promptDocument.settings.default_caption_preset_id || null
      legacyImported.value = promptDocument.settings.legacy_imported === true
      const defaultId = promptDocument.settings.default_caption_preset_id
      if ((!presetId.value || presetId.value.startsWith("builtin-caption-")) && defaultId && captionForm.prompt === defaultPrompt) await selectPreset(defaultId)
    }
    const modelDocument = await taggerApi.models()
    if (revision === refreshGeneration) {
      catalog.value = modelDocument.models
      const selected = catalog.value.find(model => model.id === selectedModelId.value)
      if (selected?.output === "natural") captionForm.profile_id = selected.profile_id || undefined
      if (!selected || (mode.value === "natural" && (previous !== llmProfiles.config.value.routes?.caption || !selected.ready))) {
        const candidates = catalog.value.filter(model => model.output === mode.value && (mode.value === "tag" || model.capabilities.includes("vision")))
        const replacement = candidates.find(preferredCaption)
          || candidates.find(model => model.runtime === runtime.value && model.ready)
          || candidates.find(model => model.runtime === "local" && model.ready)
          || candidates.find(model => model.runtime === runtime.value) || candidates[0]
        if (replacement) selectModel(replacement.id)
      }
    }
  } catch (caught) { captionError.value = caught instanceof Error ? caught.message : String(caught) }
}

function syncCaptionPath() {
  captionForm.prompt_id = captionPresets.value.some(item => item.id === presetId.value) ? presetId.value : undefined
  captionForm.system_prompt = selectedSystemPrompt.value
  captionForm.path = form.path
  captionForm.model_id = selectedModelId.value
  captionForm.runtime = runtime.value
}

function validCaptionLimit() {
  const maximum = captionForm.max_caption_length ?? 2000
  return Number.isInteger(maximum) && maximum >= 1 && maximum <= 2000
}

function validCaptionConcurrency() {
  const concurrency = captionForm.concurrency
  return Number.isInteger(concurrency) && concurrency !== undefined && concurrency >= 1 && concurrency <= 16
}

async function start() {
  if (!form.path.trim()) return ElMessage.error(t("tagger.msg.pathRequired"))
  try {
    await captionJob.start(tagJobRequest(form))
    batchId.value = captionStatus.value.job_id
    ElMessage.success(t("tagger.msg.submitted"))
  } catch (caught) {
    ElMessage.error(caught instanceof Error ? caught.message : t("tagger.msg.submitFail"))
  }
}

async function startCaption() {
  syncCaptionPath()
  if (!validCaptionLimit()) return ElMessage.error(t("tagger.caption.maxLengthRequired"))
  if (!validCaptionConcurrency()) return ElMessage.error(t("tagger.models.concurrencyRequired"))
  if (!captionForm.path.trim()) return ElMessage.error(t("tagger.msg.pathRequired"))
  if (!captionForm.profile_id) return ElMessage.error(t("tagger.caption.profileRequired"))
  if (!captionForm.prompt.trim()) return ElMessage.error(t("tagger.caption.promptRequired"))
  captionError.value = ""
  try {
    await captionJob.start({ ...captionForm, path: captionForm.path.replaceAll("\\", "/") })
    batchId.value = captionStatus.value.job_id
    ElMessage.success(t("tagger.caption.submitted"))
  } catch (caught) {
    captionError.value = caught instanceof Error ? caught.message : String(caught)
    ElMessage.error(captionError.value)
  } finally {
    captionSubmitting.value = false
  }
}

async function copyPreview(text: string) {
  try {
    await copyText(text)
    ElMessage.success(t("tagger.workspace.copied"))
  } catch {
    ElMessage.error(t("tagger.workspace.copyFailed"))
  }
}

async function previewCaption() {
  if (previewBusy.value) return
  syncCaptionPath()
  if (mode.value !== "tag" && !validCaptionLimit()) return ElMessage.error(t("tagger.caption.maxLengthRequired"))
  if (mode.value !== "tag" && !validCaptionConcurrency()) return ElMessage.error(t("tagger.models.concurrencyRequired"))
  if (!previewFile.value) return ElMessage.error(t("tagger.caption.previewPathRequired"))
  if (mode.value !== "tag" && !captionForm.profile_id) return ElMessage.error(t("tagger.caption.profileRequired"))
  previewBusy.value = true
  try {
    const configuration = { ...(mode.value === "tag" ? tagJobRequest(form) : captionForm) }
    const { path } = await schemasApi.uploadPreviewImage(previewFile.value)
    const result = await taggerApi.captionPreview({ ...configuration, image_path: path })
    previewResult.value = result.caption
  } catch (caught) {
    captionError.value = caught instanceof Error ? caught.message : String(caught)
    ElMessage.error(captionError.value)
  } finally {
    previewBusy.value = false
  }
}

async function captionAction(kind: "cancel" | "retry") {
  try {
    if (kind === "cancel") await captionJob.cancel()
    else { await captionJob.retry(); batchId.value = captionStatus.value.job_id }
    await captionJob.loadHistory()
  } catch (caught) {
    captionError.value = caught instanceof Error ? caught.message : String(caught)
    ElMessage.error(captionError.value)
  }
}

async function invoke(kind: "prefetch" | "cancel" | "reset") {
  try {
    if (kind === "prefetch") {
      const model = selectedModel.value
      if (controlsLocked.value || submitting.value || !model || model.output !== "tag" || model.runtime !== "local" || model.downloaded) return
      const response = await store.prefetch(model.id)
      ElMessage.success(t(response.data?.already_downloaded ? "tagger.msg.alreadyDownloaded" : "tagger.msg.prefetchStarted"))
      // Refresh after every prefetch response; a cached download can finish
      // before polling observes the transient downloading phase.
      catalog.value = (await taggerApi.models()).models
    } else {
      await store[kind]()
      ElMessage.success(t(kind === "cancel" ? "tagger.msg.cancelRequested" : "tagger.msg.resetDone"))
    }
  } catch (caught) {
    ElMessage.error(caught instanceof Error ? caught.message : t("tagger.msg.actionFail"))
  }
}

const dragging = ref(false)
function chooseImage(files?: FileList | null) {
  dragging.value = false
  if (!files?.length || controlsLocked.value) return
  const file = files[0]
  if (files.length !== 1 || !file || !file.type.startsWith("image/") || !/\.(png|jpe?g|webp|bmp)$/i.test(file.name) || !file.size || file.size > 20 * 1024 * 1024) {
    return ElMessage.error(t("tagger.workspace.invalidImage"))
  }
  if (thumbnail.value) URL.revokeObjectURL(thumbnail.value)
  previewFile.value = file
  thumbnail.value = URL.createObjectURL(file)
  previewResult.value = ""
  captionError.value = ""
}
function pickImage(event: Event) {
  const input = event.target as HTMLInputElement
  chooseImage(input.files)
  input.value = ""
}
onBeforeUnmount(() => { if (thumbnail.value) URL.revokeObjectURL(thumbnail.value) })

function stopPolling() {
  window.clearInterval(timer)
  timer = undefined
  captionJob.deactivate()
  llmProfiles.invalidate()
}

let refreshing = false
let refreshGeneration = 0
async function refresh() {
  if (refreshing) return
  refreshing = true
  const revision = refreshGeneration
  try {
    await store.refresh()
    await captionJob.refresh()
  } catch (caught) {
    if (revision === refreshGeneration) captionError.value = caught instanceof Error ? caught.message : t("tagger.msg.statusFail")
  } finally { refreshing = false }
}

onActivated(() => {
  const queryPath = route?.query.path
  if (typeof queryPath === "string" && queryPath.trim()) {
    form.path = queryPath
    captionForm.path = queryPath
  }
  stopPolling()
  refreshGeneration += 1
  captionJob.activate()
  void refresh()
  const requestedJob = route?.query.job_id
  const generation = refreshGeneration
  void initialiseCatalog().then(async () => {
    if (generation !== refreshGeneration || typeof requestedJob !== "string" || !requestedJob) return
    await captionJob.loadReport(requestedJob)
    if (generation !== refreshGeneration || !captionJob.report.value) return
    const snapshot = captionJob.report.value.snapshot
    const output = snapshot.mode === "tag" ? "tag" : "natural"
    const model = catalog.value.find(item => item.id === snapshot.model_id && item.output === output)
      || catalog.value.find(item => item.output === output)
    if (model) selectModel(model.id)
    historyJobId.value = requestedJob
    parametersOpen.value = false
    historyOpen.value = true
    await captionJob.loadHistory()
  })
  void captionJob.loadHistory()
  timer = window.setInterval(refresh, 1200)
})
let catalogOperation: Promise<void> | undefined
let catalogGeneration = -1
function initialiseCatalog() {
  if (catalogOperation && catalogGeneration === refreshGeneration) return catalogOperation
  catalogGeneration = refreshGeneration
  catalogLoading.value = true
  const operation = loadLlmProfiles().finally(() => { if (catalogOperation === operation) { catalogOperation = undefined; catalogLoading.value = false } })
  catalogOperation = operation
  return catalogOperation
}
onMounted(() => { queueMicrotask(() => {
  // KeepAlive activation starts polling; standalone mounts still load state.
  if (timer === undefined) {
    captionJob.activate()
    void refresh()
    void captionJob.loadHistory()
  }
  void initialiseCatalog()
}) })
onDeactivated(() => { refreshGeneration += 1; stopPolling() })
onBeforeUnmount(() => { refreshGeneration += 1; stopPolling() })
</script>

<template>
  <div class="tagger-page">
    <section class="tagger-form" :inert="parametersOpen || historyOpen">
      <header>
        <div class="tagger-choice-row tagger-method">
          <div class="tagger-segments" role="group" :aria-label="t('tagger.workspace.method')"><button :class="{ selected: mode === 'tag' }" :aria-pressed="mode === 'tag'" :disabled="controlsLocked" @click="selectMethod('tag')">Tag</button><button :class="{ selected: mode === 'natural' }" :aria-pressed="mode === 'natural'" :disabled="controlsLocked" @click="selectMethod('natural')">{{ t("tagger.workspace.caption") }}</button></div>
        </div>
        <div class="tagger-header-actions">
          <button class="tagger-tool" :title="t('tagger.caption.history')" :aria-label="t('tagger.caption.history')" :aria-expanded="historyOpen" aria-controls="caption-history" @click="historyOpen = true"><Clock />{{ t("tagger.workspace.history") }}</button>
          <button class="tagger-settings-button tagger-settings-label" data-testid="parameter-toggle" :aria-label="t('tagger.workspace.parameters')" :title="t('tagger.workspace.parameters')" :aria-expanded="parametersOpen" aria-controls="tagger-parameters" @click="parametersOpen = !parametersOpen"><Setting />{{ t("tagger.workspace.settings") }}</button>
        </div>
      </header>
      <div class="tagger-grid">
        <label class="tagger-dataset-path">{{ t("tagger.pathLabel") }}<span class="path-row"><input v-model="form.path" :disabled="busy || captionBusy || previewBusy" placeholder="/data/datasets/images" /><ManagedDatasetPicker :disabled="busy || captionBusy || previewBusy" :initial-path="form.path" :loaded="Boolean(form.path)" @select="form.path = $event" /></span></label>
      </div>
      <section class="tagger-run">
        <div class="tagger-configuration">
          <div v-show="mode === 'natural'" class="tagger-choice-row">
            <span>{{ t("tagger.workspace.source") }}</span>
            <div class="tagger-segments"><button :class="{ selected: runtime === 'local' }" :aria-pressed="runtime === 'local'" :disabled="controlsLocked || !catalog.some(model => model.runtime === 'local' && model.output === mode)" @click="selectRuntime('local')">{{ t("tagger.workspace.local") }}</button><button :class="{ selected: runtime === 'api' }" :aria-pressed="runtime === 'api'" :disabled="controlsLocked || !apiAvailable" @click="selectRuntime('api')">API</button></div>
          </div>
          <div v-if="mode === 'tag'" class="tagger-choice-row" data-testid="tagger-task">
            <span>{{ t("tagger.workspace.task") }}</span>
            <div class="tagger-segments" role="group" :aria-label="t('tagger.workspace.task')">
              <button v-for="task in TAGGER_TASKS" :key="task" type="button" :class="{ selected: taggerTask === task }" :aria-pressed="taggerTask === task" :title="t('tagger.workspace.taskHints.' + task)" :disabled="controlsLocked" :data-testid="`tagger-task-${task}`" @click="applyTaggerTask(task)">{{ t(`tagger.workspace.tasks.${task}`) }}</button>
            </div>
          </div>
          <div v-else class="tagger-choice-row" data-testid="caption-task">
            <span>{{ t("tagger.workspace.task") }}</span>
            <div class="tagger-segments" role="group" :aria-label="t('tagger.workspace.task')">
              <button v-for="task in TAGGER_TASKS" :key="task" type="button" :class="{ selected: captionTask === task }" :aria-pressed="captionTask === task" :disabled="controlsLocked" @click="chooseCaptionTask(task)">{{ t("tagger.workspace.tasks." + task) }}</button>
            </div>
          </div>
          <div class="tagger-model-row" :class="{ 'tagger-model-row-secondary': mode === 'tag' }">
            <label class="tagger-model-field" :title="mode === 'tag' ? t(modelManual ? 'tagger.workspace.modelManual' : 'tagger.workspace.modelHint') : undefined"><span>{{ t("tagger.modelLabel") }}</span>
              <ElSelect :model-value="selectedModelId" filterable :disabled="controlsLocked" :aria-label="t('tagger.modelLabel')" data-testid="model-select" @update:model-value="selectModel">
                <ElOptionGroup v-for="group in modelGroups" :key="group.name" :label="group.name"><ElOption v-for="model in group.models" :key="model.id" :label="model.model" :value="model.id"><span>{{ model.model }}</span><small class="tagger-option-state">{{ availabilityLabel(model) }}</small></ElOption></ElOptionGroup>
              </ElSelect>
            </label>
            <span v-if="catalogLoading" role="status">{{ t("tagger.models.loading") }}</span>
            <button v-if="captionError" class="secondary-action" :disabled="catalogLoading" @click="initialiseCatalog">{{ t("datasetManage.retry") }}</button>
            <template v-if="mode === 'tag'">
              <span v-if="selectedModel?.downloaded" class="tagger-model-state">{{ t("tagger.workspace.downloaded") }}</span>
              <button v-else-if="selectedModel?.runtime === 'local' && status.phase !== 'downloading'" type="button" class="inline-config-button" data-testid="prefetch-model" :disabled="controlsLocked || submitting" @click="invoke('prefetch')">{{ t("tagger.prefetch") }}</button>
            </template>
            <button v-else type="button" class="inline-config-button" data-testid="llm-model-management" :title="selectedModel ? availabilityLabel(selectedModel) : undefined" @click="profileEditorOpen = true">{{ t("tagger.caption.manageProfiles") }}</button>
          </div>
          <p v-if="mode === 'natural' && runtime === 'api'" class="caption-route-hint remote">{{ t("tagger.caption.remoteFirst") }}</p>
          <div v-if="mode === 'natural'" class="tagger-choice-row">
            <label for="caption-quick-preset">{{ t("tagger.batch.output") }}</label>
            <div class="tagger-preset-row">
              <select id="caption-quick-preset" class="tagger-conflict-select" :value="captionTask ? presetId : ''" :disabled="controlsLocked" @change="changeQuickPreset">
                <option v-if="!captionTask" disabled value="">{{ t("tagger.caption.customPrompt") }}</option>
                <optgroup :label="t('tagger.caption.builtins')"><option v-for="preset in quickPresets" :key="preset.id" :value="preset.id">{{ preset.name }}</option></optgroup>
              </select>
            </div>
          </div>
          <p v-if="mode === 'natural' && !presetLanguageSupported" class="caption-preset-incompatible" role="alert">{{ t("tagger.caption.unsupportedLanguage") }}</p>
          <div class="tagger-choice-row">
            <label for="tagger-conflict">{{ t("tagger.conflictLabel") }}</label>
            <select v-if="mode === 'tag'" id="tagger-conflict" v-model="form.batch_output_action_on_conflict" :disabled="controlsLocked" class="tagger-conflict-select"><option value="ignore">{{ t("tagger.conflict.ignore") }}</option><option value="copy">{{ t("tagger.conflict.copy") }}</option><option value="prepend">{{ t("tagger.conflict.prepend") }}</option><option value="append">{{ t("tagger.conflict.append") }}</option></select>
            <select v-else id="tagger-conflict" v-model="captionForm.conflict_action" :disabled="controlsLocked" class="tagger-conflict-select"><option value="ignore">{{ t("tagger.conflict.ignore") }}</option><option value="copy">{{ t("tagger.conflict.copy") }}</option></select>
          </div>
          <div v-if="mode === 'tag'" class="tagger-grid tagger-keywords">
            <label>{{ t("tagger.additionalTagsLabel") }}<input v-model="form.additional_tags" name="additional_tags" :disabled="controlsLocked" /></label>
            <label>{{ t("tagger.excludeTagsLabel") }}<input v-model="form.exclude_tags" name="exclude_tags" :disabled="controlsLocked" /></label>
          </div>
        </div>
        <button v-if="busy && !captionBusy" class="danger-action tagger-start" :disabled="submitting" @click="invoke('cancel')">{{ t("tagger.cancel") }}</button>
        <button v-else-if="captionBusy" class="danger-action tagger-start" :disabled="captionSubmitting" @click="captionAction('cancel')">{{ t("tagger.cancel") }}</button>
        <button v-else class="primary-action tagger-start" :disabled="captionSubmitting || submitting || previewBusy || catalogLoading || !modelReady" @click="mode === 'tag' ? start() : startCaption()">{{ t("tagger.start") }}</button>
        <CaptionBatchView v-if="showBatch" :status="captionStatus" :busy="captionBusy" @close="batchId = null" @copy="copyPreview" />
        <section v-else class="tagger-trial">
          <div class="tagger-grid caption-preview-controls">
            <div class="trial-heading">
              <h2>{{ t("tagger.workspace.preview") }}</h2>
              <div v-if="previewFile" class="tagger-actions"><button class="secondary-action" :disabled="captionSubmitting || previewBusy || captionBusy || busy || catalogLoading || !modelReady || !previewFile" @click="previewCaption">{{ t(previewBusy ? "tagger.workspace.testing" : previewResult ? "tagger.workspace.retryPreview" : "tagger.caption.preview") }}</button></div>
            </div>
            <label class="trial-drop" :class="{ dragging }" @dragover.prevent="dragging = !controlsLocked" @dragleave="dragging = false" @drop.prevent="chooseImage($event.dataTransfer?.files)">
              <input type="file" accept=".png,.jpg,.jpeg,.webp,.bmp" :disabled="controlsLocked" :aria-label="t('tagger.workspace.previewHint')" @change="pickImage" />
              <img v-if="thumbnail" :src="thumbnail" :alt="previewFile?.name" :title="previewFile?.name" />
              <UploadFilled v-else aria-hidden="true" />
              <span v-if="!thumbnail">{{ t("tagger.workspace.previewHint") }}</span>
            </label>
            <div v-if="previewResult" class="caption-preview wide-field">
              <div class="trial-heading">
                <strong>{{ t("tagger.caption.previewResult") }}</strong>
                <button type="button" class="trial-copy" :aria-label="t('tagger.workspace.copyResult')" :title="t('tagger.workspace.copyResult')" @click="copyPreview(previewResult)"><CopyDocument /></button>
              </div>
              <p>{{ previewResult }}</p>
            </div>
            <p v-else-if="previewBusy" class="tagger-preview-empty">{{ t("tagger.workspace.testing") }}</p>
          </div>
        </section>
        <div class="tagger-feedback tagger-actions">
          <div class="tagger-run-status" aria-live="polite">
            <template v-if="showBatch && status.phase !== 'downloading'"><p v-if="captionError" role="alert">{{ captionError }}</p><p v-if="captionStatus.phase === 'error'" role="alert">{{ captionStatus.message }}</p></template>
            <template v-else-if="busy && !captionBusy"><p>{{ status.message || t("tagger.idle") }}</p><p v-if="error" role="alert">{{ error }}</p><div v-if="status.phase === 'downloading'" class="meter" data-testid="tagger-download-progress"><header><span>{{ t("tagger.downloadMeter") }}</span><b>{{ downloadPercent }}%</b></header><div><i :style="{ width: downloadPercent + '%' }" /></div><small>{{ status.download.filename }}</small></div></template>
            <template v-else-if="captionBusy || previewBusy || captionStatus.failed || captionError || (captionStatus.phase === 'error')"><p>{{ captionStatus.message || t(mode === 'tag' ? "tagger.idle" : "tagger.caption.idle") }}</p><p v-if="captionError" role="alert">{{ captionError }}</p><CaptionJobProgress v-if="captionBusy || captionStatus.total || captionStatus.failed" :status="captionStatus" /><p v-if="captionStatus.failed">{{ t("tagger.caption.failed", { n: captionStatus.failed }) }}</p></template>
            <p v-else-if="error" role="alert">{{ error }}</p>
          </div>
          <button v-if="captionStatus.failed" class="secondary-action" data-testid="retry-failed" :disabled="captionBusy || captionSubmitting || busy" @click="captionAction('retry')">{{ t("tagger.caption.retryFailed") }}</button>
        </div>
      </section>
    </section>
    <button v-if="parametersOpen || historyOpen" class="tagger-panel-backdrop" :aria-label="t('tagger.workspace.close')" @click="parametersOpen = false; historyOpen = false" />
    <aside v-show="parametersOpen" id="tagger-parameters" ref="settingsPanel" class="tagger-parameters" :aria-label="t('tagger.workspace.settings')" @keydown.esc="parametersOpen = false">
      <header>
        <div><h2>{{ t("tagger.workspace.settings") }}</h2><small>{{ selectedModel?.model || selectedModelId }}</small></div>
        <button class="tagger-settings-button" data-testid="parameter-close" :aria-label="t('tagger.workspace.close')" @click="parametersOpen = false"><Close /></button>
      </header>
      <fieldset :disabled="controlsLocked" class="settings-body">
        <template v-if="mode === 'tag'">
          <div class="tagger-grid setting-numbers">
            <label>{{ t("tagger.thresholdLabel") }}<input v-model.number="form.threshold" type="number" min="0" max="1" step="0.05" /></label><label>{{ t("tagger.characterThresholdLabel") }}<input v-model.number="form.character_threshold" type="number" min="0" max="1" step="0.05" /></label></div>
          <div class="setting-toggles"><label><input v-model="form.replace_underscore" type="checkbox" role="switch" />{{ t("tagger.replaceUnderscore") }}</label><label><input v-model="form.escape_tag" type="checkbox" role="switch" />{{ t("tagger.escapeTag") }}</label><label><input v-model="form.add_rating_tag" type="checkbox" role="switch" />{{ t("tagger.addRatingTag") }}</label><label><input v-model="form.add_model_tag" type="checkbox" role="switch" />{{ t("tagger.addModelTag") }}</label></div>
          <details v-if="form.replace_underscore" class="setting-fold">
            <summary>{{ t("tagger.batch.exceptions") }}</summary>
            <div class="tagger-grid"><textarea v-model="form.replace_underscore_excludes" rows="3" :aria-label="t('tagger.batch.exceptions')" /></div>
          </details>
        </template>
        <template v-else>
          <div class="tagger-grid setting-numbers">
            <label>{{ t("tagger.models.maxTokens") }}<input v-model.number="captionForm.max_tokens" type="number" min="1" max="8192" /></label>
            <label>{{ t("tagger.models.temperature") }}<input v-model.number="captionForm.temperature" type="number" min="0" max="2" step="0.1" /></label>
            <label>{{ t("tagger.models.concurrency") }}<input v-model.number="captionForm.concurrency" data-testid="caption-concurrency" type="number" min="1" max="16" step="1" /></label>
            <label>{{ t("tagger.batch.characters") }}<input v-model.number="captionForm.max_caption_length" class="caption-max-length" type="number" min="1" max="2000" step="1" /></label>
          </div>
          <CaptionPromptEditor v-model:preset-id="presetId" v-model:name="presetName" v-model:prompt="captionForm.prompt" v-model:system-prompt="selectedSystemPrompt" :language="captionForm.language" :presets="captionPresets" :builtins="editorPresets" :saving="presetSaving" :legacy-count="legacyPresetCount" @select="selectPreset" @save="savePreset()" @save-as="savePreset(false, true)" @restore-default="selectPreset(purposeId(captionTask || 'general', builtinCaptionPreset(captionForm.language, captionDetail === 'brief' ? 'brief' : 'detailed').id))" @restore="restorePrompt" @remove="savePreset(true)" @import-legacy="importLegacyPresets" @refresh="refreshPromptPresets" />
          <p v-if="captionForm.language === 'en' && /[\u3400-\u9fff]/.test(captionForm.prompt + selectedSystemPrompt)" role="status">{{ t("tagger.caption.englishPromptHint") }}</p>
          <p v-if="runtime === 'api'" class="caption-privacy">{{ t("tagger.caption.privacy") }}</p>
        </template>
      </fieldset>
      <footer>
        <button class="tagger-restore" :disabled="controlsLocked" @click="restoreParameters"><RefreshLeft />{{ t("tagger.workspace.restore") }}</button>
        <button class="tagger-tool" data-testid="reset-status" :disabled="submitting || busy || captionBusy || previewBusy" @click="invoke('reset')">{{ t("tagger.reset") }}</button>
      </footer>
    </aside>
    <aside v-show="historyOpen" id="caption-history" ref="historyPanel" class="tagger-parameters tagger-history-panel" :aria-label="t('tagger.caption.history')" @keydown.esc="historyOpen = false">
      <header><h2>{{ t("tagger.caption.history") }}</h2><button class="tagger-settings-button" :aria-label="t('tagger.workspace.close')" @click="historyOpen = false"><Close /></button></header>
        <section class="caption-history">
          <button type="button" :disabled="maintenanceBusy || captionJob.historyBusy.value" @click="captionJob.loadHistory">{{ t("tagger.caption.refreshHistory") }}</button>
          <label>{{ t("tagger.caption.selectReport") }}<select v-model="historyJobId" :disabled="maintenanceBusy" @change="captionJob.loadReport(historyJobId)"><option value="">{{ t("tagger.caption.selectReport") }}</option><option v-for="job in captionJob.jobs.value" :key="job.job_id || ''" :value="job.job_id || ''">{{ job.mode }} · {{ job.phase }} · {{ job.succeeded }}/{{ job.total }} · {{ job.job_id?.slice(0, 8) }}</option></select></label>
          <button v-if="captionStatus.job_id && captionStatus.total && !captionBusy" type="button" @click="batchId = captionStatus.job_id; historyOpen = false">{{ t("tagger.batch.review") }}</button>
          <button v-if="captionStatus.job_id" type="button" :disabled="maintenanceBusy || captionJob.reportBusy.value" @click="captionJob.loadReport(captionStatus.job_id!)">{{ t("tagger.caption.currentReport") }}</button>
          <p v-if="captionJob.reportBusy.value" role="status">{{ t("tagger.caption.loadingReport") }}</p>
          <div v-if="captionJob.report.value" class="caption-report" aria-live="polite">
            <strong>{{ captionJob.report.value.job_id }}</strong>
            <p>{{ t("tagger.caption.reportPrivacy") }}</p>
            <div class="caption-maintenance">
              <button type="button" :disabled="maintenanceBusy || captionBusy || captionJob.reportBusy.value" @click="maintainHistory('rollback')">{{ t("tagger.caption.rollback") }}</button>
              <button type="button" :disabled="maintenanceBusy || captionBusy || captionJob.reportBusy.value" @click="maintainHistory('delete')">{{ t("tagger.caption.deleteHistory") }}</button>
            </div>
            <p v-if="maintenanceResult?.job_id === captionJob.report.value.job_id" role="status">{{ t("tagger.caption.rollbackResult", { restored: maintenanceResult.restored, conflicts: maintenanceResult.conflicts, skipped: maintenanceResult.skipped }) }}</p>
            <ul v-if="maintenanceResult?.job_id === captionJob.report.value.job_id"><li v-for="item in maintenanceResult.items" :key="item.filename">{{ item.filename }} · {{ item.status }}<template v-if="item.code"> · {{ item.code }}</template></li></ul>
            <dl v-for="(item, index) in captionJob.report.value.report.items" :key="index"><dt>{{ item.filename }} · {{ item.status }}</dt><dd v-if="item.code || item.error">{{ [item.code, item.error].filter(Boolean).join(' · ') }}</dd><dd v-if="item.profile_id">{{ t("tagger.caption.reportProfile") }}: {{ item.profile_id }} · {{ item.profile_revision }}</dd><dd v-if="item.prompt_revision">{{ t("tagger.caption.reportPrompt") }}: {{ item.prompt_revision }}</dd><dd v-if="item.before_hash || item.after_hash">{{ t("tagger.caption.reportHashes") }}: {{ item.before_hash || '∅' }} → {{ item.after_hash || '∅' }}</dd><dd v-if="item.cached">{{ t("tagger.caption.reportCached") }}</dd></dl>
          </div>
        </section>
    </aside>
    <LlmSettingsDialog v-model="profileEditorOpen" @saved="loadLlmProfiles" />
  </div>
</template>
