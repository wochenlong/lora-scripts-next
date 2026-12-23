<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"
import { Rank, Search, MoreFilled, RefreshLeft, ArrowLeft, ArrowRight } from "@element-plus/icons-vue"
import { useI18n } from "vue-i18n"
import { enginesApi, type EngineStatus } from "../api/engines"
import {
  ENGINE_CATALOG,
  type EngineDefinition,
} from "../engines/catalog"
import { readEnginePrefs, writeEnginePrefs } from "../engines/prefs"
import { readEngineOrder, saveEngineOrder, moveEngine, matchesEngineFilter, type EngineFilter } from "../engines/listPreferences"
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
const rememberLast = ref(readEnginePrefs().rememberLast)
const defaultEngine = ref(readEnginePrefs().defaultEngine ?? "kohya")
const catalogIds = ENGINE_CATALOG.map((engine) => engine.id)
const order = ref(readEngineOrder(catalogIds))
const saving = ref(false)
const settingsDisabled = computed(() => saving.value || !engineSettingsState.ready || engineSettingsState.loading)
const canImportLegacy = computed(() => Object.keys(legacyEngineImport()).length > 0)
function syncSettings() {
  const prefs = readEnginePrefs()
  defaultEngine.value = prefs.defaultEngine ?? "kohya"
  rememberLast.value = prefs.rememberLast
  order.value = readEngineOrder(catalogIds)
}
watch(() => engineSettingsState.settings, syncSettings)
const query = ref("")
const filter = ref<EngineFilter>("all")
const page = ref(1)
const pageSize = 5
const filters: EngineFilter[] = ["all", "installed", "not_installed"]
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

const visibleCards = computed(() => cards.value.filter(({ engine, status }) => matchesEngineFilter(
  [engine.id, t(engine.nameKey), t(engine.summaryKey), ...engine.tags.map((tag) => t(`settings.engines.tags.${tag}`))].join(" "),
  status.state, query.value, filter.value,
)))
const pageCount = computed(() => Math.max(1, Math.ceil(visibleCards.value.length / pageSize)))
const pageCards = computed(() => visibleCards.value.slice((page.value - 1) * pageSize, page.value * pageSize))
watch([query, filter], () => { page.value = 1 })
watch(pageCount, (count) => { page.value = Math.min(page.value, count) })
watch(page, () => { menuId.value = null; endDrag() })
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

function moveByMenu(id: string, direction: "top" | "up" | "down") {
  const visible = pageCards.value.map((card) => card.engine.id as string)
  const index = visible.indexOf(id)
  const target = direction === "top" ? order.value[0] : visible[index + (direction === "up" ? -1 : 1)]
  if (target) persistOrder(moveEngine(order.value, id, target, direction === "down"))
  if (direction === "top") page.value = 1
}

function restoreOrder() {
  persistOrder([...catalogIds])
  page.value = 1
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

function clearFilters() {
  query.value = ""
  filter.value = "all"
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

async function saveRemember(field: "defaultEngine" | "rememberLast") {
  if (settingsDisabled.value) return
  saving.value = true
  try {
    await writeEnginePrefs(field === "defaultEngine"
      ? { defaultEngine: defaultEngine.value }
      : { rememberLast: rememberLast.value })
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

    <section class="engines-toolbar" :aria-label="t('settings.engines.toolbarAria')">
      <label class="toolbar-field">
        <span>{{ t("settings.engines.defaultEngine.label") }}</span>
        <div class="toolbar-default">
          <select v-model="defaultEngine" :disabled="settingsDisabled" :aria-label="t('settings.engines.defaultEngine.label')" @change="saveRemember('defaultEngine')">
            <option v-for="item in ENGINE_CATALOG" :key="item.id" :value="item.id">{{ t(item.nameKey) }}</option>
          </select>
        </div>
      </label>

      <label class="toolbar-remember" :title="t('settings.engines.rememberLast.hintShort')">
        <input v-model="rememberLast" role="switch" :disabled="settingsDisabled" type="checkbox" @change="saveRemember('rememberLast')">
        <span>
          <b>{{ t("settings.engines.rememberLast.label") }}</b>
        </span>
      </label>
    </section>

    <div class="engines-list-head">
      <h3 class="visually-hidden">{{ t("settings.engines.listTitle") }} <span aria-live="polite">{{ visibleCards.length }} / {{ cards.length }}</span></h3>
      <div class="engine-list-tools">
        <label class="engine-search">
          <Search aria-hidden="true" />
          <input v-model="query" type="search" :aria-label="t('settings.engines.list.search')" :placeholder="t('settings.engines.list.search')">
        </label>
        <div class="engine-filter" role="group" :aria-label="t('settings.engines.list.filter')">
          <button v-for="item in filters" :key="item" type="button" :data-filter="item" :aria-pressed="filter === item" @click="filter = item">{{ t(`settings.engines.list.${item}`) }}</button>
        </div>
        <div class="engine-more">
          <button type="button" class="engine-more-btn" :title="t('settings.engines.list.options')" :aria-label="t('settings.engines.list.options')" :aria-expanded="menuId === 'list'" @click.stop="toggleMenu('list')"><MoreFilled /></button>
          <div v-if="menuId === 'list'" class="engine-more-menu">
            <button type="button" :disabled="settingsDisabled" @click="restoreOrder"><RefreshLeft />{{ t("settings.engines.list.restore") }}</button>
          </div>
        </div>
      </div>
    </div>

    <div class="engine-rows">
      <article
        v-for="(card, index) in pageCards"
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
          @keydown.alt.up.prevent="moveByMenu(card.engine.id, 'up')"
          @keydown.alt.down.prevent="moveByMenu(card.engine.id, 'down')"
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
              v-else-if="card.status.state === 'ready' || card.status.state === 'installed_unverified'"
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
                <button type="button" data-action="top" :disabled="settingsDisabled || order[0] === card.engine.id" @click="moveByMenu(card.engine.id, 'top')">{{ t("settings.engines.list.top") }}</button>
                <button type="button" data-action="up" :disabled="settingsDisabled || index === 0" @click="moveByMenu(card.engine.id, 'up')">{{ t("settings.engines.list.up") }}</button>
                <button type="button" data-action="down" :disabled="settingsDisabled || index === pageCards.length - 1" @click="moveByMenu(card.engine.id, 'down')">{{ t("settings.engines.list.down") }}</button>
                <hr>
                <button type="button" @click="openManage(card.engine.id)">{{ t("settings.engines.list.details") }}</button>
                <button type="button" @click="refresh()">{{ t("settings.engines.actions.refresh") }}</button>
                <button type="button" role="menuitem" :disabled="!runtimePath(card.status)" @click="copyPath(card.status)">{{ t("settings.engines.actions.copyPath") }}</button>
                <button
                  v-if="card.status.state === 'broken'"
                  type="button"
                  role="menuitem"
                  :disabled="loadingId === card.engine.id || card.status.diagnosis?.code === 'host_no_gpu'"
                  @click="install(card.engine.id, 'repair')"
                >
                  {{ t("settings.engines.actions.repair") }}
                </button>
                <button
                  type="button"
                  role="menuitem"
                  data-testid="engine-menu-upgrade"
                  :disabled="loadingId === card.engine.id || !card.status.facts?.update_available"
                  @click="install(card.engine.id, 'upgrade')"
                >
                  {{ t("settings.engines.actions.upgrade") }}
                </button>
                <button
                  type="button"
                  role="menuitem"
                  :disabled="loadingId === card.engine.id || !['broken', 'installed_unverified', 'ready'].includes(card.status.state)"
                  @click="install(card.engine.id, 'reinstall')"
                >
                  {{ t("settings.engines.actions.reinstall") }}
                </button>
                <button
                  type="button"
                  role="menuitem"
                  class="is-danger"
                  :disabled="loadingId === card.engine.id || ['installing', 'auditing', 'not_installed', 'coming_soon', 'unknown'].includes(card.status.state)"
                  @click="uninstall(card.engine.id)"
                >
                  {{ t("settings.engines.actions.uninstall") }}
                </button>
                <button type="button" role="menuitem" @click="openManage(card.engine.id)">{{ t("settings.engines.actions.viewLog") }}</button>
              </div>
            </div>
          </template>
        </div>
      </article>
    </div>

    <nav v-if="pageCount > 1" class="engine-pagination" :aria-label="t('settings.engines.list.pagination')">
      <button
          type="button" class="engine-more-btn" data-page="previous" :disabled="page === 1"
        :title="t('settings.engines.list.previous')" :aria-label="t('settings.engines.list.previous')" @click="page--"><ArrowLeft /></button>
      <span aria-live="polite">{{ page }} / {{ pageCount }}</span>
      <button
          type="button" class="engine-more-btn" data-page="next" :disabled="page === pageCount"
        :title="t('settings.engines.list.next')" :aria-label="t('settings.engines.list.next')" @click="page++"><ArrowRight /></button>
    </nav>

    <div v-if="!visibleCards.length" class="engine-list-empty">
      <p>{{ t("settings.engines.list.empty") }}</p>
      <button type="button" class="secondary-action engine-clear-filters" @click="clearFilters">{{ t("settings.engines.list.clear") }}</button>
    </div>

    <Teleport to="body">
      <div v-if="manageCard" class="ds-modal-backdrop" @click.self="closeManage">
        <section class="ds-sheet engine-manage-modal" role="dialog">
          <header class="ds-sheet-head">
            <div>
              <p class="ds-kicker">{{ t(manageCard.engine.nameKey) }}</p>
              <h3>{{ t("settings.engines.actions.manage") }}</h3>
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
          <div v-if="manageCard.status.state === 'broken'" class="fast-actions" style="margin: 0.75rem 0">
            <button
              type="button"
              class="primary-action"
              data-testid="manage-repair"
              :disabled="loadingId === manageCard.engine.id || manageCard.status.diagnosis?.code === 'host_no_gpu'"
              @click="install(manageCard.engine.id, 'repair')"
            >
              {{ t("settings.engines.actions.repair") }}
            </button>
            <button
              type="button"
              class="secondary-action"
              :disabled="loadingId === manageCard.engine.id"
              @click="install(manageCard.engine.id, 'reinstall')"
            >
              {{ t("settings.engines.actions.reinstall") }}
            </button>
          </div>
          <div class="engine-console">
            <header>
              <span>{{ phase || t("settings.engines.console.idle") }}</span>
              <b>{{ progress }}%</b>
            </header>
            <div class="install-progress"><i :style="{ width: `${progress}%` }" /></div>
            <pre>{{ logs.length && activeConsoleId === manageCard.engine.id ? logs.join("\n") : t("settings.engines.console.waiting") }}</pre>
          </div>
        </section>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.engines-manager { min-width: 0; grid-template-columns: minmax(0, 1fr); gap: 8px; }
.engines-manager .engines-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  min-height: 0;
  padding: 4px 0 20px;
  margin-bottom: 10px;
}
.toolbar-field, .toolbar-remember { display: flex; align-items: center; gap: 12px; font-size: 14px; color: var(--text); }
.toolbar-field { min-width: 0; }
.toolbar-default { min-width: 0; }
.toolbar-default select { width: 200px; max-width: 100%; }
.toolbar-remember b { font-weight: 400; }
.toolbar-remember input {
  appearance: none;
  flex: none;
  width: 32px;
  height: 19px;
  margin: 0;
  padding: 3px;
  border-radius: 12px;
  background: var(--text-faint);
  cursor: pointer;
  order: 1;
}
.toolbar-remember input::after { content: ""; display: block; width: 13px; height: 13px; border-radius: 50%; background: white; }
.toolbar-remember input:checked { background: var(--accent); }
.toolbar-remember input:checked::after { transform: translateX(13px); }
.engine-list-tools { width: 100%; gap: 12px; }
.engine-search { background: var(--surface-soft); border-radius: 10px; }
.engine-filter { margin-left: auto; background: transparent; border: none; padding: 0; }
.engine-filter button[aria-pressed=true] { background: var(--accent-soft); box-shadow: none; color: var(--accent); }
.engines-manager .engine-row { padding: 18px 0; column-gap: 12px; }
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
  .toolbar-field, .toolbar-remember { width: 100%; justify-content: space-between; }
  .toolbar-default select { width: 160px; }
  .engine-filter { margin: 0 auto 0 0; }
  .engines-manager .engine-row { padding: 14px 0; grid-template-columns: 18px minmax(0, 1fr) auto; column-gap: 6px; }
  .engine-row-actions { grid-column: 3; gap: 0; }
  .engine-row-actions .engine-primary:not([data-testid="engine-repair"]) { min-width: 0; padding: 0 10px; }
  .engine-logo { display: none; }
  .engine-drag-handle { width: 18px; }
  .engine-title-line { gap: 4px 8px; }
}
</style>
