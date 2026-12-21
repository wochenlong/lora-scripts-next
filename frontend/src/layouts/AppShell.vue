<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { useRoute } from "vue-router"
import { useI18n } from "vue-i18n"
import DesktopSetup from "../components/DesktopSetup.vue"
import { firstRunKey } from "../training/firstRun"
import NavGlyph from "./NavGlyph.vue"
import { Cpu, DataLine, FolderOpened, Menu as MenuIcon, QuestionFilled, Setting } from "@element-plus/icons-vue"
import { storeToRefs } from "pinia"
import { useAppStore } from "../stores/app"
import { useDownloadSourcesStore } from "../stores/downloadSources"
import { useTasksStore } from "../stores/tasks"
import GenericFloatingExtensionHost from "../components/extensions/GenericFloatingExtensionHost.vue"
import { DEFAULT_SELECTION, normalizeModel, resolveModule, type TrainingEngine, type TrainingTarget } from "../training/modules"
import { readRecentTrainingSelection, writeRecentTrainingSelection } from "../training/recent"
import { ENGINE_PREFS_CHANGED, lastSelectionFor } from "../engines/prefs"
import { engineSettingsState, loadEngineSettings } from "../engines/settings"

async function retrySettings() {
  try { await loadEngineSettings() } catch { /* Shared error remains visible. */ }
}

const route = useRoute()
const { t } = useI18n()
const mobileOpen = ref(false)
const appStore = useAppStore()
const tasksStore = useTasksStore()
const downloadSourcesStore = useDownloadSourcesStore()
const desktop = "__NEXT_TRAINER_DESKTOP__" in window
const setupOpen = ref(false)
watch(() => route.matched.length, (count) => {
  if (!count || !desktop || route.path !== "/") return
  setupOpen.value = !readRecentTrainingSelection()
  try { setupOpen.value &&= localStorage.getItem(firstRunKey) !== "1" } catch { /* Session only */ }
  if (route.query.setup === "1") setupOpen.value = true
}, { immediate: true })
const { version } = storeToRefs(appStore)
const { showNavBadge, navBadgeCount, activeCount } = storeToRefs(tasksStore)
const recentTraining = ref(readRecentTrainingSelection() || DEFAULT_SELECTION)
const prefsRevision = ref(0)
function refreshEnginePrefs() {
  prefsRevision.value++
}
const versionLabel = computed(() => {
  if (!version.value) return "beta"
  const pre = /(?:alpha|beta|rc)/i.test(version.value)
  return pre ? `v${version.value} · ${t("app.prerelease")}` : `v${version.value}`
})

const trainingTo = computed(() => {
  // Re-read hydrated preferences after returning from settings.
  void route.fullPath
  void prefsRevision.value
  const remembered = lastSelectionFor(recentTraining.value.model)
  if (!remembered) return { path: "/training" }
  return { path: "/training", query: {
    model: recentTraining.value.model,
    engine: remembered.engine,
    target: remembered.target,
  } }
})

const sections = computed(() => [
  { key: "training", to: trainingTo.value, icon: Cpu, match: ["/training", "/lora/", "/dreambooth/"] },
  { key: "dataset", to: "/dataset", icon: FolderOpened, match: ["/dataset", "/tagger.html", "/native-tageditor.html", "/dataset-editor.html", "/tageditor.html"] },
  { key: "tasks", to: "/tasks", icon: DataLine, match: ["/tasks", "/task.html", "/tensorboard.html"] },
  { key: "settings", to: "/settings", icon: Setting, match: ["/settings", "/other/"] },
])

const currentPath = computed(() => route.path)
function isActive(match: readonly string[]) {
  return match.some((prefix) => currentPath.value.startsWith(prefix))
}

let tasksPoll: number | undefined

function clearAttentionIfOnTasks() {
  const path = route.path
  if (path.startsWith("/tasks") || path.startsWith("/task.html") || path.startsWith("/tensorboard.html")) {
    tasksStore.clearAttention()
  }
}

function rememberCurrentTraining() {
  if (route.path !== "/training") return
  const model = normalizeModel(route.query.model)
  const engine = typeof route.query.engine === "string" ? route.query.engine as TrainingEngine : undefined
  const target = typeof route.query.target === "string" ? route.query.target as TrainingTarget : undefined
  if (!model || !engine || !target || !resolveModule(model, engine, target)) return
  const selection = { model, engine, target }
  recentTraining.value = selection
  writeRecentTrainingSelection(selection)
}

onMounted(() => {
  window.addEventListener(ENGINE_PREFS_CHANGED, refreshEnginePrefs)
  window.addEventListener("storage", refreshEnginePrefs)
  appStore.loadVersion()
  void downloadSourcesStore.checkOnce()
  void tasksStore.refresh({ silent: true })
  tasksPoll = window.setInterval(() => tasksStore.refresh({ silent: true }), 4000)
  clearAttentionIfOnTasks()
  rememberCurrentTraining()
})

watch(() => route.fullPath, () => {
  clearAttentionIfOnTasks()
  rememberCurrentTraining()
})
onBeforeUnmount(() => {
  window.removeEventListener(ENGINE_PREFS_CHANGED, refreshEnginePrefs)
  window.removeEventListener("storage", refreshEnginePrefs)
  if (tasksPoll !== undefined) window.clearInterval(tasksPoll)
})
</script>

<template>
  <DesktopSetup v-if="setupOpen" @done="setupOpen = false" />
  <div v-else class="app-shell" :class="{ 'desktop-shell': desktop }">
    <header class="mobile-header">
      <button class="icon-button" :aria-label="t('nav.openNav')" @click="mobileOpen = !mobileOpen"><el-icon><MenuIcon /></el-icon></button>
      <RouterLink class="mobile-brand" to="/">{{ desktop ? t("nav.home") : t("app.brand") }}</RouterLink>
    </header>
    <button v-if="mobileOpen" class="sidebar-mask" :aria-label="t('nav.closeNav')" @click="mobileOpen = false" />
    <aside class="sidebar" :class="{ 'is-open': mobileOpen }">
      <RouterLink v-if="!desktop" class="brand" to="/" @click="mobileOpen = false">
        <svg class="brand-mark" viewBox="0 0 38 36" aria-hidden="true">
          <defs>
            <linearGradient id="trainer-mark" x2="0.72" y2="1">
              <stop stop-color="#f77da3" />
              <stop offset="1" stop-color="var(--brand-end)" />
            </linearGradient>
          </defs>
          <path fill="url(#trainer-mark)" d="M0 36V6Q0 0 6 0H10L29 23V0H38V30Q38 36 32 36H28L9 13V36Z" />
        </svg>
        <span><strong>{{ t("app.brand") }}</strong><small>{{ versionLabel }}</small></span>
      </RouterLink>
      <nav class="navigation" :aria-label="t('nav.mainAria')">
        <RouterLink v-if="desktop" class="nav-link desktop-home" to="/" exact-active-class="active" @click="mobileOpen = false">
          <NavGlyph name="home" /><span class="nav-label">{{ t("nav.home") }}</span>
        </RouterLink>
        <RouterLink
          v-for="section in sections"
          :key="section.key"
          :to="section.to"
          class="nav-link"
          :class="{ active: isActive(section.match) }"
          :aria-label="section.key === 'tasks' && showNavBadge ? t('nav.tasksWithBadge', { n: navBadgeCount }) : undefined"
          @click="mobileOpen = false"
        >
          <NavGlyph v-if="desktop" :name="section.key" />
          <el-icon v-else><component :is="section.icon" /></el-icon>
          <span class="nav-label">
            {{ t(`nav.${section.key}`) }}
            <i
              v-if="section.key === 'tasks' && showNavBadge"
              class="nav-badge"
              :class="{ 'nav-badge-dot': activeCount === 0 }"
              :title="activeCount > 0 ? t('nav.tasksBadgeHint', { n: activeCount }) : t('nav.tasksBadgeUnread')"
            >{{ activeCount > 0 ? (activeCount > 9 ? "9+" : activeCount) : "" }}</i>
          </span>
        </RouterLink>
      </nav>
      <footer class="sidebar-footer">
        <RouterLink to="/help/guide.html" class="nav-link help-link" @click="mobileOpen = false">
          <el-icon><QuestionFilled /></el-icon><span>{{ t("nav.help") }}</span>
        </RouterLink>
        <a href="https://github.com/wochenlong/lora-scripts-next" target="_blank" rel="noreferrer" class="github-link">GitHub</a>
      </footer>
    </aside>
    <main class="app-content">
      <div v-if="engineSettingsState.error" role="alert" class="engine-settings-error">
        <span>{{ engineSettingsState.error }}</span>
        <el-button :loading="engineSettingsState.loading" @click="retrySettings">{{ t("engineSettings.retry") }}</el-button>
      </div>
      <RouterView />
    </main>
    <GenericFloatingExtensionHost />
  </div>
</template>
