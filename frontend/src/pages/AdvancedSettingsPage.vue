<script setup lang="ts">
import { ref } from "vue"
import { ElMessage } from "element-plus"
import { useI18n } from "vue-i18n"
import { UI_CONFIGS_KEY } from "../i18n"
import DownloadSourcesPanel from "../components/DownloadSourcesPanel.vue"

const { t } = useI18n()
function readUiConfigs(): Record<string, unknown> {
  try {
    const parsed = JSON.parse(localStorage.getItem(UI_CONFIGS_KEY) || "{}")
    return parsed && typeof parsed === "object" ? parsed as Record<string, unknown> : {}
  } catch { return {} }
}

const url = ref(String(readUiConfigs().tensorboard_url ?? ""))

function saveUrl() {
  const configs = readUiConfigs()
  if (url.value.trim()) configs.tensorboard_url = url.value.trim()
  else delete configs.tensorboard_url
  localStorage.setItem(UI_CONFIGS_KEY, JSON.stringify(configs))
  ElMessage.success(t("settings.ui.saved"))
}
</script>

<template>
  <DownloadSourcesPanel />
  <details class="settings-fold">
    <summary>{{ t("settings.ui.tensorboardUrl") }}</summary>
    <form class="settings-card" @submit.prevent="saveUrl">
      <input v-model="url" :aria-label="t('settings.ui.tensorboardUrl')" :placeholder="t('settings.ui.tensorboardPlaceholder')">
      <small>{{ t("settings.ui.tensorboardHint") }}</small>
      <div class="form-actions"><button class="primary-action">{{ t("settings.ui.save") }}</button></div>
    </form>
  </details>
</template>
