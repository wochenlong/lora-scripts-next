<script setup lang="ts">
import { onMounted, ref } from "vue"
import { ElButton, ElMessage } from "element-plus"
import { useI18n } from "vue-i18n"
import { datasetApi } from "../api/dataset"
import type { LlmConfig } from "../api/llm"
import { useTagTranslations } from "../composables/useTagTranslations"
import LlmSettingsDialog from "../components/LlmSettingsDialog.vue"

const { t } = useI18n()
const cacheCount = ref(0)
const clearingCache = ref(false)
const error = ref("")
function applyCachePolicy(config: LlmConfig) {
  useTagTranslations().configureCache(config.cache.translation !== false, config.revision || JSON.stringify(config.profiles))
}

async function loadCacheCount() {
  try { cacheCount.value = (await datasetApi.tagTranslationCache()).total }
  catch { cacheCount.value = 0 }
}

async function clearCache() {
  clearingCache.value = true
  error.value = ""
  try {
    await datasetApi.clearTagTranslationCache()
    useTagTranslations().clearCache()
    cacheCount.value = 0
    ElMessage.success(t("settings.api.cacheCleared"))
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : String(caught)
  } finally {
    clearingCache.value = false
  }
}

onMounted(() => { void loadCacheCount() })
</script>

<template>
  <section class="settings-card">
    <h2>{{ t("settings.api.title") }}</h2>
    <LlmSettingsDialog :model-value="true" embedded @saved="applyCachePolicy">
    <details class="llm-advanced-settings api-cache-maintenance">
      <summary>{{ t("datasetEditor.caption.translationCache", { n: cacheCount }) }}</summary>
      <div class="caption-translation-cache-row">
        <el-button :loading="clearingCache" @click="clearCache">{{ clearingCache ? t("datasetEditor.caption.translationCacheClearing") : t("datasetEditor.caption.translationCacheClear") }}</el-button>
        <small v-if="error" class="caption-translation-error" role="alert">{{ error }}</small>
      </div>
    </details>
    </LlmSettingsDialog>
  </section>
</template>

<style scoped>
.api-cache-maintenance { margin-top: 16px; }
</style>
