<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"
import { Rank, MoreFilled } from "@element-plus/icons-vue"
import { useI18n } from "vue-i18n"
import { enginesApi, type EngineStatus } from "../api/engines"
import {
  ENGINE_CATALOG,
  type EngineDefinition,
} from "../engines/catalog"
import { readEnginePrefs, writeEnginePrefs } from "../engines/prefs"
import { readEngineOrder, saveEngineOrder, moveEngine } from "../engines/listPreferences"
import type { TrainingEngine } from "../training/modules"
import { engineSettingsState, legacyEngineImport, importLegacyEngineSettings, writeDiffsynthCacheDir } from "../engines/settings"

const { t } = useI18n()
const loadingId = ref<string | null>(null)
const statuses = ref<Record<string, EngineStatus>>({})
const logs = ref<string[]>([])
const progress = ref(0)
const phase = ref("")
const activeConsoleId = ref<string | null>(null)
const manageId = ref<string | null>(null)
const cacheDir = ref("")
const menuId = ref<string | null>(null)
const defaultEngine = ref(readEnginePrefs().defaultEngine ?? "kohya")
const catalogIds = ENGINE_CATALOG.map((engine) => engine.id)
const order = ref(readEngineOrder(catalogIds))
const saving = ref(false)
const settingsDisabled = computed(() => saving.value || !engineSettingsState.ready || engineSettingsState.loading)
const canImportLegacy = computed(() => Object.keys(legacyEngineImport()).length > 0)
function syncSettings() {
  const prefs = readEnginePrefs()
  defaultEngine.value = prefs.defaultEngine ?? "kohya"
  order.value = readEngineOrder(catalogIds)
}
watch(() => engineSettingsState.settings, syncSettings)
const draggedId = ref<string | null>(null)
const dropTarget = ref<string | null>(null)
let pointerStart: { x: number; y: number; id: string } | null = null
let timer: number | undefined
let logSource: EventSource | undefined
let progressSource: EventSource | undefined

const MANAGED_ENGINES = new Set(["kohya", "anima-fast", "musubi", "ai-toolkit", "diffsynth", "moss", "kohaku-moss"])
const INSTALL_STREAM_BASE: Record<string, string> = {
  kohya: "/api/engines/kohya/install",
  "anima-fast": "/api/engines/anima-fast/install",
  musubi: "/api/engines/musubi/install",
  diffsynth: "/api/engines/diffsynth/install",
  moss: "/api/engines/moss/install",
  "kohaku-moss": "/api/engines/kohaku-moss/install",
  "ai-toolkit": "/api/engines/ai-toolkit/install",
}

function isManaged(id: string) {
  return MANAGED_ENGINES.has(id)
}

function isProductDefault(id: string) {
  return id === defaultEngine.value
}

function workingStatus(id: string): EngineStatus | undefined {
  const status = statuses.value[id]
  return status && ["installing", "auditing"].includes(status.state) ? status : undefined
}

const cards = computed(() => order.value.flatMap((id) => {
  const engine = ENGINE_CATALOG.find((item) => item.id === id)
  if (!engine) return []
  const status = statuses.value[engine.id] || defaultStatus(engine)
  return [{ engine, status }]
}))

const manageCard = computed(() => cards.value.find((card) => card.engine.id === manageId.value) || null)

async function persistOrder(next: string[]) {
  if (settingsDisabled.value) return
  saving.value = true
  order.value = next
  menuId.value = null
  try {
    await saveEngineOrder(next)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : t("engineSettings.saveFailed"))
  } finally {
    syncSettings()
    saving.value = false
  }
}

function moveByKey(id: string, delta: -1 | 1) {
  const target = order.value[order.value.indexOf(id) + delta]
  if (target) void persistOrder(moveEngine(order.value, id, target, delta === 1))
}

function hasRuntime(status: EngineStatus) {
  return ["ready", "installed_unverified", "broken"].includes(status.state)
}

function startDrag(event: DragEvent, id: string) {
  if (settingsDisabled.value) { event.preventDefault(); return }
  draggedId.value = id
  menuId.value = null
  if (event.dataTransfer) {
    event.dataTransfer.effectAllowed = "move"
    event.dataTransfer.setData("text/plain", id)
  }
}

function overRow(event: DragEvent, id: string) {
  if (!draggedId.value || draggedId.value === id) return
  event.preventDefault()
  dropTarget.value = id
  if (event.dataTransfer) event.dataTransfer.dropEffect = "move"
}

function endDrag() {
  draggedId.value = null
  dropTarget.value = null
  pointerStart = null
}

function startPointer(event: PointerEvent, id: string) {
  if (event.button !== 0 || settingsDisabled.value) return
  event.preventDefault()
  pointerStart = { x: event.clientX, y: event.clientY, id }
  ;(event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId)
  menuId.value = null
}

function movePointer(event: PointerEvent) {
  if (!pointerStart) return
  if (!draggedId.value && Math.hypot(event.clientX - pointerStart.x, event.clientY - pointerStart.y) < 6) return
  draggedId.value = pointerStart.id
  const row = document.elementFromPoint(event.clientX, event.clientY)?.closest<HTMLElement>(".engine-row")
  const target = row?.dataset.engine
  dropTarget.value = target && target !== draggedId.value ? target : null
}

function finishPointer() {
  if (draggedId.value && dropTarget.value) {
    persistOrder(moveEngine(order.value, draggedId.value, dropTarget.value))
  }
  endDrag()
}

function dropRow(event: DragEvent, target: string) {
  if (!draggedId.value) return
  event.preventDefault()
  persistOrder(moveEngine(order.value, draggedId.value, target))
  endDrag()
}

function defaultStatus(engine: EngineDefinition): EngineStatus {
  if (engine.kind === "builtin") return { id: engine.id, state: "ready", featureEnabled: true }
  if (engine.kind === "planned") return { id: engine.id, state: "coming_soon", featureEnabled: false }
  return { id: engine.id, state: "unknown", featureEnabled: true }
}

function closeStreams() {
  logSource?.close()
  progressSource?.close()
  logSource = undefined
  progressSource = undefined
}

function stopPolling() {
  if (timer !== undefined) {
    window.clearInterval(timer)
    timer = undefined
  }
}

function attachStreams(engineId: string, taskId: string, logUrl?: string, progressUrl?: string) {
  closeStreams()
  activeConsoleId.value = engineId
  manageId.value = engineId
  const base = INSTALL_STREAM_BASE[engineId] || INSTALL_STREAM_BASE["anima-fast"]
  logSource = new EventSource(logUrl || `${base}/log/stream/${taskId}`)
  logSource.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data)
      if (data.text) logs.value.push(data.text)
      if (data.done) logSource?.close()
    } catch {
      logs.value.push(event.data)
    }
  }
  progressSource = new EventSource(progressUrl || `${base}/progress/stream/${taskId}`)
  progressSource.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data)
      if (data.type === "progress") {
        progress.value = Number(data.percent || 0)
        phase.value = data.message || data.phase || ""
      }
      if (data.done || data.type === "done") progressSource?.close()
    } catch { /* ignore */ }
  }
}

async function refresh(reportError = true) {
  try {
    const list = await enginesApi.list()
    const next: Record<string, EngineStatus> = {}
    for (const item of list) next[item.id] = item
    statuses.value = next
    const active = activeConsoleId.value ? workingStatus(activeConsoleId.value) : undefined
    const working = active ?? [...MANAGED_ENGINES].map((id) => workingStatus(id)).find(Boolean)
    if (working?.facts?.task_id && !logSource) attachStreams(working.id, working.facts.task_id)
    if (!working) stopPolling()
  } catch (error) {
    if (reportError) ElMessage.error(error instanceof Error ? error.message : t("settings.engines.msg.statusFail"))
  }
}

async function install(engineId: TrainingEngine, mode: "install" | "repair" | "reinstall" | "upgrade" = "install") {
  menuId.value = null
  try {
    const confirmKey =
      mode === "reinstall"
        ? (engineId === "kohya" ? "settings.engines.confirm.kohyaReinstall" : "settings.engines.confirm.reinstall")
        : mode === "repair"
          ? "settings.engines.confirm.repair"
          : mode === "upgrade"
            ? "settings.engines.confirm.upgrade"
            : `settings.engines.confirm.install.${engineId}`
    const titleKey =
      mode === "reinstall"
        ? "settings.engines.actions.reinstall"
        : mode === "repair"
          ? "settings.engines.actions.repair"
          : mode === "upgrade"
            ? "settings.engines.actions.upgrade"
            : "settings.engines.actions.install"
    await ElMessageBox.confirm(t(confirmKey), t(titleKey), { type: "warning" })
    loadingId.value = engineId
    logs.value = []
    progress.value = 0
    phase.value = ""
    const result =
      mode === "reinstall"
        ? await enginesApi.reinstall(engineId)
        : mode === "repair"
          ? await enginesApi.repair(engineId)
          : mode === "upgrade"
            ? await enginesApi.upgrade(engineId)
            : await enginesApi.install(engineId)
    if (result.alreadyReady) {
      if (result.status) statuses.value = { ...statuses.value, [engineId]: result.status }
      ElMessage.success(t("settings.engines.msg.ready"))
      return
    }
    if (result.taskId) {
      attachStreams(engineId, result.taskId, result.logStream, result.progressStream)
      if (!timer) timer = window.setInterval(() => refresh(false), 2000)
    }
    await refresh(false)
    ElMessage.success(t("settings.engines.msg.started"))
  } catch (error) {
    if (error !== "cancel" && error !== "close") {
      ElMessage.error(error instanceof Error ? error.message : t("settings.engines.msg.fail"))
    }
  } finally {
    loadingId.value = null
  }
}

async function uninstall(engineId: TrainingEngine) {
  menuId.value = null
  try {
    const mainEnv = statuses.value[engineId]?.facts?.mode === "main_env"
    await ElMessageBox.confirm(
      t(mainEnv ? "settings.engines.confirm.uninstallMainEnv" : "settings.engines.confirm.uninstall"),
      t("settings.engines.actions.uninstall"),
      { type: "warning" },
    )
    loadingId.value = engineId
    const status = await enginesApi.uninstall(engineId)
    statuses.value = { ...statuses.value, [engineId]: status }
    logs.value = []
    progress.value = 0
    if (manageId.value === engineId) manageId.value = null
    ElMessage.success(t("settings.engines.msg.uninstalled"))
  } catch (error) {
    if (error !== "cancel" && error !== "close") {
      ElMessage.error(error instanceof Error ? error.message : t("settings.engines.msg.fail"))
    }
  } finally {
    loadingId.value = null
  }
}

async function setDefault(id: TrainingEngine) {
  menuId.value = null
  if (settingsDisabled.value) return
  saving.value = true
  try {
    await writeEnginePrefs({ defaultEngine: id })
    ElMessage.success(t("settings.engines.msg.prefsSaved"))
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : t("engineSettings.saveFailed"))
  } finally {
    syncSettings()
    saving.value = false
  }
}

async function importLegacy() {
  if (settingsDisabled.value) return
  saving.value = true
  try {
    await ElMessageBox.confirm(t("engineSettings.importConfirm"), t("engineSettings.import"), { type: "warning" })
    await importLegacyEngineSettings()
    ElMessage.success(t("settings.engines.msg.prefsSaved"))
  } catch (error) {
    if (error !== "cancel" && error !== "close") {
      ElMessage.error(error instanceof Error ? error.message : t("engineSettings.saveFailed"))
    }
  } finally {
    syncSettings()
    saving.value = false
  }
}

function openManage(engineId: string) {
  menuId.value = null
  manageId.value = engineId
  if (engineId === "diffsynth") cacheDir.value = engineSettingsState.settings?.paths?.diffsynth_cache ?? ""
}

async function saveCacheDir() {
  if (settingsDisabled.value) return
  saving.value = true
  try {
    await writeDiffsynthCacheDir(cacheDir.value)
    ElMessage.success(t("settings.engines.msg.prefsSaved"))
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : t("engineSettings.saveFailed"))
  } finally {
    saving.value = false
  }
}

function closeManage() {
  manageId.value = null
}

function toggleMenu(engineId: string) {
  menuId.value = menuId.value === engineId ? null : engineId
}

function runtimePath(status: EngineStatus) {
  return status.runtime?.animaRoot || status.runtime?.musubiRoot || status.runtime?.toolkitRoot || status.runtime?.environmentPath || ""
}

async function copyPath(status: EngineStatus) {
  menuId.value = null
  const path = runtimePath(status)
  if (!path) {
    ElMessage.warning(t("settings.engines.msg.noPath"))
    return
  }
  try {
    await navigator.clipboard.writeText(path)
    ElMessage.success(t("settings.engines.msg.pathCopied"))
  } catch {
    ElMessage.info(path)
  }
}

function displayVersion(engine: EngineDefinition, status: EngineStatus) {
  return status.runtime?.version || engine.version
}

function onDocClick(event: MouseEvent) {
  const target = event.target as HTMLElement | null
  if (!target?.closest(".engine-more")) menuId.value = null
}

onMounted(async () => {
  document.addEventListener("click", onDocClick)
  await refresh()
  const working = [...MANAGED_ENGINES].map((id) => workingStatus(id)).find(Boolean)
  if (working) timer = window.setInterval(() => refresh(false), 2000)
})

onBeforeUnmount(() => {
  document.removeEventListener("click", onDocClick)
  stopPolling()
  closeStreams()
})
</script>

<template>
  <div class="engines-settings engines-manager">
    <header class="engines-page-head visually-hidden">
      <div>
        <h2>{{ t("settings.engines.title") }}</h2>
      </div>
    </header>
    <button v-if="canImportLegacy" type="button" data-action="import-legacy" :disabled="settingsDisabled" @click="importLegacy">{{ t("engineSettings.import") }}</button>

    <div class="engine-rows">
      <article
        v-for="card in cards"
        :key="card.engine.id"
        class="engine-row"
        :data-engine="card.engine.id"
        :data-state="card.status.state"
        :class="{ 'is-dragging': draggedId === card.engine.id, 'is-drop-target': dropTarget === card.engine.id }"
        @dragover="overRow($event, card.engine.id)"
        @dragleave="dropTarget === card.engine.id && (dropTarget = null)"
        @drop="dropRow($event, card.engine.id)"
      >
        <button
          type="button" class="engine-drag-handle" draggable="true"
          :disabled="settingsDisabled"
          :title="t('settings.engines.list.reorder', { name: t(card.engine.nameKey) })"
          :aria-label="t('settings.engines.list.reorder', { name: t(card.engine.nameKey) })"
          @dragstart="startDrag($event, card.engine.id)" @dragend="endDrag"
          @pointerdown="startPointer($event, card.engine.id)" @pointermove="movePointer"
          @pointerup="finishPointer" @pointercancel="endDrag" @lostpointercapture="endDrag"
          @keydown.esc="endDrag"
          @keydown.alt.up.prevent="moveByKey(card.engine.id, -1)"
          @keydown.alt.down.prevent="moveByKey(card.engine.id, 1)"
        ><Rank aria-hidden="true" /></button>
        <div class="engine-row-main">
          <div class="engine-logo" :data-engine="card.engine.id">{{ card.engine.mark }}</div>
          <div class="engine-copy">
            <div class="engine-title-line">
              <h4>{{ t(card.engine.nameKey) }}</h4>
              <span v-if="isProductDefault(card.engine.id)" class="engine-badge is-default">{{ t("settings.engines.badges.currentDefault") }}</span>
              <span v-if="card.status.state === 'ready'" class="engine-badge is-ready">{{ t("settings.engines.badges.installed") }}</span>
              <span v-else-if="['installing', 'auditing'].includes(card.status.state)" class="engine-badge is-busy">{{ t(`settings.engines.state.${card.status.state}`) }}</span>
              <span v-else-if="card.status.state === 'broken'" class="engine-badge is-broken">{{ t("settings.engines.state.broken") }}</span>
              <span v-else class="engine-badge is-missing" :class="{ 'visually-hidden': card.status.state === 'not_installed' && isManaged(card.engine.id) && card.status.featureEnabled }">{{ t(`settings.engines.state.${card.status.state}`) }}</span>
              <span v-if="card.engine.recommended && !isProductDefault(card.engine.id)" class="engine-badge is-rec">{{ t("settings.engines.badges.recommended") }}</span>
              <span v-if="card.status.facts?.mode === 'main_env'" class="engine-badge is-default" data-testid="engine-main-env-badge">{{ t("settings.engines.badges.mainEnv") }}</span>
              <span v-if="card.status.facts?.update_available" class="engine-badge is-update" data-testid="engine-update-badge">{{ t("settings.engines.badges.updateAvailable") }}</span>
            </div>
            <p class="engine-support" :title="t(card.engine.summaryKey)">
              {{ card.engine.tags.map(tag => t(`settings.engines.tags.${tag}`)).join(" · ") }}
            </p>
          </div>
        </div>

        <div class="engine-row-actions">
          <template v-if="isManaged(card.engine.id)">
            <button
              v-if="card.status.state === 'broken'"
              type="button"
              class="primary-action engine-primary"
              data-testid="engine-repair"
              :disabled="loadingId === card.engine.id || card.status.diagnosis?.code === 'host_no_gpu'"
              @click="install(card.engine.id, 'repair')"
            >
              {{ t("settings.engines.actions.repair") }}
            </button>
            <button
              v-else-if="hasRuntime(card.status) && card.status.facts?.update_available"
              type="button"
              class="secondary-action engine-primary"
              data-testid="engine-row-upgrade"
              :disabled="loadingId === card.engine.id"
              @click="install(card.engine.id, 'upgrade')"
            >
              {{ t("settings.nav.update") }}
            </button>
            <button
              v-else-if="hasRuntime(card.status)"
              type="button"
              class="secondary-action engine-primary"
              :disabled="loadingId === card.engine.id"
              @click="openManage(card.engine.id)"
            >
              {{ t("settings.engines.actions.manage") }}
            </button>
            <button
              v-else
              type="button"
              class="primary-action engine-primary"
              :disabled="loadingId === card.engine.id || ['installing', 'auditing', 'coming_soon'].includes(card.status.state) || !card.status.featureEnabled"
              @click="install(card.engine.id, 'install')"
            >
              {{ ["installing", "auditing"].includes(card.status.state) ? t("settings.engines.actions.installing") : t("settings.engines.actions.install") }}
            </button>

            <div class="engine-more">
              <button type="button" class="engine-more-btn" :title="t('settings.engines.actions.more')" :aria-label="t('settings.engines.actions.more')" :aria-expanded="menuId === card.engine.id" @click.stop="toggleMenu(card.engine.id)"><MoreFilled /></button>
              <div v-if="menuId === card.engine.id" class="engine-more-menu" @keydown.esc="menuId = null">
                <button v-if="!isProductDefault(card.engine.id)" type="button" data-action="default" :disabled="settingsDisabled" @click="setDefault(card.engine.id)">{{ t("settings.engines.list.setDefault") }}</button>
                <button type="button" data-action="details" @click="openManage(card.engine.id)">{{ t("settings.engines.list.details") }}</button>
                <button v-if="hasRuntime(card.status)" type="button" class="is-danger" :disabled="loadingId === card.engine.id" @click="uninstall(card.engine.id)">{{ t("settings.engines.actions.uninstall") }}</button>
              </div>
            </div>
          </template>
        </div>
      </article>
    </div>

    <Teleport to="body">
      <div v-if="manageCard" class="ds-modal-backdrop" @click.self="closeManage">
        <section class="ds-sheet engine-manage-modal" role="dialog" aria-labelledby="engine-dialog-name" @keydown.esc="closeManage">
          <header class="ds-sheet-head">
            <div>
              <h3 id="engine-dialog-name">{{ t(manageCard.engine.nameKey) }}</h3>
              <p class="ds-sheet-lead">{{ t(`settings.engines.hint.${manageCard.status.state}`) }}</p>
            </div>
            <button type="button" class="ds-close" :aria-label="t('settings.engines.downloadSources.close')" @click="closeManage">×</button>
          </header>
          <p>{{ t(manageCard.engine.summaryKey) }}</p>
          <div class="engine-meta-cols">
            <div><small>{{ t("settings.engines.meta.version") }}</small><b>{{ displayVersion(manageCard.engine, manageCard.status) }}</b></div>
            <div><small>{{ t("settings.engines.meta.updated") }}</small><b>{{ manageCard.engine.updatedAt }}</b></div>
          </div>
          <p v-if="runtimePath(manageCard.status)" class="engine-path">
            <span>{{ t("settings.engines.meta.path") }}</span>
            <code>{{ runtimePath(manageCard.status) }}</code>
          </p>
          <p v-if="manageCard.status.facts?.mode === 'main_env'" class="engine-path">
            <span>{{ t("settings.engines.meta.mainEnvPython") }}</span>
            <code>{{ manageCard.status.facts.main_env_python }}</code>
          </p>
          <div v-if="manageCard.engine.id === 'diffsynth'" class="engine-cache-dir" data-testid="diffsynth-cache-dir">
            <label>
              <span>{{ t("settings.engines.cacheDir.label") }}</span>
              <input v-model="cacheDir" type="text" :disabled="settingsDisabled" :placeholder="t('settings.engines.cacheDir.placeholder')">
            </label>
            <small>{{ t("settings.engines.cacheDir.hint") }}</small>
            <button type="button" class="secondary-action" :disabled="settingsDisabled || saving" @click="saveCacheDir">{{ t("settings.engines.cacheDir.save") }}</button>
          </div>
          <div v-if="manageCard.status.facts?.update_available" class="engine-drift" data-testid="engine-drift">
            <p>{{ t("settings.engines.meta.drift") }}</p>
            <ul>
              <li v-for="entry in manageCard.status.facts.drift" :key="entry.name">
                <code>{{ entry.name }}</code>: {{ entry.installed ?? t("settings.engines.meta.driftMissing") }} → {{ entry.spec }}
              </li>
            </ul>
            <button
              type="button"
              class="primary-action"
              data-testid="engine-upgrade"
              :disabled="loadingId === manageCard.engine.id"
              @click="install(manageCard.engine.id, 'upgrade')"
            >
              {{ t("settings.engines.actions.upgrade") }}
            </button>
          </div>
          <div class="fast-actions">
            <button type="button" class="secondary-action" data-action="refresh" @click="refresh()">{{ t("settings.engines.actions.refresh") }}</button>
            <button v-if="runtimePath(manageCard.status)" type="button" class="secondary-action" @click="copyPath(manageCard.status)">{{ t("settings.engines.actions.copyPath") }}</button>
            <button
              v-if="manageCard.status.state === 'broken'"
              type="button"
              class="primary-action"
              data-testid="manage-repair"
              :disabled="loadingId === manageCard.engine.id || manageCard.status.diagnosis?.code === 'host_no_gpu'"
              @click="install(manageCard.engine.id, 'repair')"
            >
              {{ t("settings.engines.actions.repair") }}
            </button>
            <button
              v-if="hasRuntime(manageCard.status)"
              type="button"
              class="secondary-action"
              data-action="reinstall"
              :disabled="loadingId === manageCard.engine.id"
              @click="install(manageCard.engine.id, 'reinstall')"
            >
              {{ t("settings.engines.actions.reinstall") }}
            </button>
          </div>
          <div v-if="activeConsoleId === manageCard.engine.id" class="engine-console">
            <header>
              <span>{{ phase || t("settings.engines.console.idle") }}</span>
              <b>{{ progress }}%</b>
            </header>
            <div class="install-progress"><i :style="{ width: `${progress}%` }" /></div>
            <pre>{{ logs.length ? logs.join("\n") : t("settings.engines.console.waiting") }}</pre>
          </div>
        </section>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.engine-manage-modal.ds-sheet { background: var(--surface); }
.engine-manage-modal > p { font-size: 14px; }
.engine-manage-modal .fast-actions { margin: 18px 0 0; flex-wrap: wrap; }
.engine-manage-modal .engine-console { margin-top: 16px; }
.engines-manager { min-width: 0; grid-template-columns: minmax(0, 1fr); gap: 8px; }
.engine-row:nth-last-child(-n+2) .engine-more-menu { top: auto; bottom: calc(100% + 6px); }
.engines-manager .engine-row { padding: 16px 0; column-gap: 12px; }
.engine-title-line { gap: 10px; }
.engine-title-line h4 { font-weight: 600; }
.engine-row-main { align-items: center; }
.engine-copy .engine-support { margin: 0; color: var(--text-soft); line-height: 1.55; overflow-wrap: anywhere; }
.engine-title-line .engine-badge { font-size: 12px; font-weight: 400; padding: 0; background: transparent; border: none; }
.engine-badge.is-default { color: var(--accent); }
.engine-badge.is-rec { color: var(--text-soft); }
.engine-more-btn { border: none; }
.engine-more-btn:hover, .engine-more-btn[aria-expanded=true] { background: var(--surface-inset); }
.engine-row-actions .engine-primary:not([data-testid="engine-repair"]) {
  min-width: 66px;
  background: var(--surface-inset);
  color: var(--text);
  font-weight: 500;
  border-radius: 18px;
  border: none;
}
.engine-row-actions .engine-primary:enabled:hover { background: var(--accent-soft); color: var(--accent); }
@media (hover: hover) and (min-width: 641px) {
  .engines-manager .engine-row { grid-template-columns: minmax(0, 1fr) auto; }
  .engine-row-main, .engine-drag-handle { grid-area: 1 / 1; }
  .engine-drag-handle { width: 42px; height: 42px; opacity: 0; z-index: 1; }
  .engine-drag-handle:is(:hover, :focus-visible) { opacity: 1; background: var(--surface-inset); border-radius: 12px; }
}
.engine-row.is-drop-target { box-shadow: inset 0 2px var(--accent); }
@media (max-width: 640px) {
  .engines-manager .engine-row { padding: 14px 0; grid-template-columns: 18px minmax(0, 1fr) auto; column-gap: 6px; }
  .engine-row-actions { grid-column: 3; gap: 0; }
  .engine-row-actions .engine-primary:not([data-testid="engine-repair"]) { min-width: 0; padding: 0 10px; }
  .engine-logo { display: none; }
  .engine-drag-handle { width: 18px; }
  .engine-title-line { gap: 4px 8px; }
}
</style>
