<script setup lang="ts">
import { computed, onMounted, ref } from "vue"
import { useI18n } from "vue-i18n"
import { systemApi, type UpdateCheckData, type VersionData } from "../api/system"
import { trainerVersion as version } from "../utils/trainerVersion"
import { useTasksStore } from "../stores/tasks"

const { t } = useI18n()
const tasks = useTasksStore()
const busy = computed(() => tasks.tasks.some(task => ["RUNNING", "QUEUED"].includes(task.status) && task.lane !== "maintenance"))
const installed = ref<VersionData>()
const release = ref<UpdateCheckData>()
const checking = ref(false)
const failed = ref(false)
const repo = "https://github.com/wochenlong/lora-scripts-next"

const current = computed(() => version(installed.value?.version) || version(release.value?.current))
const latest = computed(() => version(release.value?.latest))
const state = computed(() => {
  if (checking.value) return "checking"
  if (failed.value || release.value?.error || !latest.value) return "checkFail"
  if (!current.value) return "unknown"
  if (version(release.value?.current) !== current.value) return "checkFail"
  if (release.value?.has_update) return "available"
  return current.value === latest.value ? "uptoDate" : "ahead"
})

async function refresh(force = false) {
  checking.value = true
  failed.value = false
  release.value = undefined
  // Render the local version as soon as it arrives, even when GitHub is offline.
  await Promise.all([
    systemApi.getVersion().then(info => { installed.value = info }).catch(() => { installed.value = undefined }),
    systemApi.checkUpdate(force).then(info => { release.value = info }).catch(() => { failed.value = true }),
  ])
  checking.value = false
}

onMounted(() => {
  void tasks.refresh().catch(() => undefined)
  void refresh()
})
</script>

<template>
  <section class="settings-card update-center">
    <header class="product">
      <svg class="brand-mark" viewBox="0 0 38 36" aria-hidden="true">
          <defs>
            <linearGradient id="about-trainer-mark" x2="0.72" y2="1">
              <stop stop-color="#f77da3" />
              <stop offset="1" stop-color="var(--brand-end)" />
            </linearGradient>
          </defs>
          <path fill="url(#about-trainer-mark)" d="M0 36V6Q0 0 6 0H10L29 23V0H38V30Q38 36 32 36H28L9 13V36Z" />
        </svg>
      <div>
        <h2>Next Trainer</h2>
        <div class="version-line">
          <span>{{ t("settings.update.current") }} <strong>{{ current ? 'v' + current : checking ? '…' : t("settings.update.unknown") }}</strong></span>
          <span v-if="installed?.commit">Git · <code>{{ installed.commit }}</code></span>
          <span v-if="version(installed?.launcher_version)">{{ t("settings.update.launcher") }} v{{ version(installed?.launcher_version) }}</span>
        </div>
      </div>
      <button type="button" class="secondary-action" :disabled="checking" @click="refresh(true)">{{ t(checking ? "settings.update.checking" : "settings.update.check") }}</button>
    </header>
    <div class="release-status" role="status" :data-kind="state">
      <span v-if="state === 'unknown'">{{ t("settings.update.localFail") }}</span>
      <span v-else>{{ t('settings.update.' + state, { version: latest }) }}</span>
      <a v-if="state === 'available'" :href="repo + '/releases'" target="_blank" rel="noopener noreferrer">{{ t("settings.update.view") }} ↗</a>
    </div>
    <p v-if="busy" class="training-warning">{{ t("settings.update.trainingBusy") }}</p>
    <nav class="project-links" :aria-label="t('about.linksTitle')">
      <a :href="repo" target="_blank" rel="noopener noreferrer">{{ t("about.source") }} ↗</a>
      <a :href="repo + '/releases'" target="_blank" rel="noopener noreferrer">{{ t("about.releases") }} ↗</a>
      <a :href="repo + '/issues'" target="_blank" rel="noopener noreferrer">{{ t("about.issues") }} ↗</a>
    </nav>
  </section>
</template>

<style scoped>
.settings-card.update-center { gap: 16px; padding-bottom: 8px; }
.product, .project-links, .version-line, .release-status { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 16px; }
.product > div { flex: 1; min-width: 160px; }
.product .brand-mark { width: 44px; height: 42px; }
.update-center .product h2 { margin: 0 0 4px; font-size: 20px; }
.version-line { color: var(--text-soft); font-size: 13px; gap: 4px 12px; }
.version-line strong { color: var(--text); font-weight: 500; }
.product button { border-radius: 10px; min-height: 36px; }
.release-status, .training-warning { font-size: 14px; color: var(--text-soft); margin: 0; }
.release-status[data-kind="available"] { color: var(--accent); }
.project-links { font-size: 13px; gap: 12px 24px; }
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
@media(max-width: 490px) {
  .product .brand-mark { display: none; }
  .product { gap: 8px; }
}
</style>
