<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue"
import { ElDialog, ElMessageBox } from "element-plus"
import { useI18n } from "vue-i18n"
import { chatEndpoint, isLoopback } from "../api/chatEndpoint"
import { isVerifiedProfile, llmApi, type LlmConfig, type LlmProfile, type LocalSelection, type LocalVisionStatus } from "../api/llm"
import ProviderModelField from "./ProviderModelField.vue"
import ManagedVisionModel from "./ManagedVisionModel.vue"
import { useTagTranslations } from "../composables/useTagTranslations"

const props = defineProps<{ modelValue: boolean; embedded?: boolean }>()
const emit = defineEmits<{ "update:modelValue": [value: boolean]; saved: [config: LlmConfig] }>()
const { t } = useI18n()
const draft = ref<LlmConfig>({ version: 5, profiles: [], routes: {}, prompt_presets: [], cache: {} })
const committed = ref("")
const loading = ref(false)
const loaded = ref(false)
const saving = ref(false)
const testing = ref("")
const error = ref("")
const result = ref("")
const configConflict = ref(false)

function applyCachePolicy(config: LlmConfig) {
  useTagTranslations().configureCache(config.cache.translation !== false, config.revision || JSON.stringify(config.profiles))
}

function publishConfig(config: LlmConfig) {
  applyCachePolicy(config)
  emit("saved", config)
}
let generation = 0
const local = ref<LocalVisionStatus>({ state: "missing", installed: false, downloaded_bytes: 0, total_bytes: 0 })
const localBusy = ref(false)
const runtimeConfigBusy = ref(false)
let synchronizedRuntime = ""
let localTimer: ReturnType<typeof setInterval> | undefined
let localRequest: AbortController | undefined

function stopMonitoring() {
  if (localTimer !== undefined) clearInterval(localTimer)
  localTimer = undefined
  localRequest?.abort()
  localRequest = undefined
}

async function loadLocal(revision: number) {
  if (localBusy.value || localRequest || revision !== generation) return
  const request = new AbortController()
  localRequest = request
  try {
    const value = await llmApi.localVisionStatus(request.signal)
    if (request.signal.aborted || revision !== generation) return
    local.value = value
    if (value.state !== "running") synchronizedRuntime = ""
    await syncReadyRuntime(revision)
  } catch (caught) {
    if (!request.signal.aborted && revision === generation) error.value = caught instanceof Error ? caught.message : String(caught)
  } finally {
    if (localRequest === request) localRequest = undefined
  }
}

async function refreshRuntimeConfig(revision: number): Promise<boolean> {
  if (!loaded.value || revision !== generation || runtimeConfigBusy.value || saving.value || testing.value) return false
  runtimeConfigBusy.value = true
  try {
    const config = await llmApi.config()
    if (revision !== generation) return false
    const baseline = JSON.parse(committed.value) as LlmConfig
    const latest = normalize(config)
    const merged = mergeRuntimeConfig(baseline, draft.value, latest)
    if (merged.conflict) {
      // Do not attach a new revision to fields still based on an older snapshot.
      // Keep the complete draft until the user explicitly reloads the server copy.
      configConflict.value = true
      error.value = t("llm.runtimeConfigConflict")
    } else {
      draft.value = merged.config
      committed.value = JSON.stringify(latest)
    }
    publishConfig(config)
    return true
  } finally {
    if (revision === generation) runtimeConfigBusy.value = false
  }
}

async function syncReadyRuntime(revision: number) {
  if (local.value.state !== "running" || localBusy.value || revision !== generation) return
  // Setup returns before the background diagnostics register its Profile.
  // Publish that later registration while retaining the user's live draft.
  const key = JSON.stringify([local.value.model_id, local.value.endpoint, local.value.port])
  if (key === synchronizedRuntime) return
  if (await refreshRuntimeConfig(revision) && revision === generation) synchronizedRuntime = key
}

async function manageLocal(action: "setup" | "start" | "stop" | "cancel" | "select", selection?: LocalSelection) {
  if (localBusy.value || runtimeConfigBusy.value) return
  localBusy.value = true
  error.value = ""
  const revision = generation
  try {
    localRequest?.abort()
    const status = action === "select" ? await llmApi.selectLocalModel(selection!) : await llmApi.localVisionAction(action)
    if (revision !== generation) return
    local.value = status
    if (await refreshRuntimeConfig(revision) && revision === generation) {
      synchronizedRuntime = status.state === "running" ? JSON.stringify([status.model_id, status.endpoint, status.port]) : ""
    }
  } catch (caught) {
    if (revision === generation) error.value = caught instanceof Error ? caught.message : String(caught)
  } finally {
    localBusy.value = false
  }
}

onBeforeUnmount(() => { generation += 1; stopMonitoring() })

const profiles = computed(() => [...draft.value.profiles].sort((a, b) => Number(b.source === "remote") - Number(a.source === "remote")))
const dirty = computed(() => JSON.stringify(draft.value) !== committed.value)
const textProfiles = computed(() => profiles.value.filter(profile => (profile.source !== "managed-local" || profile === managedProfile.value) && isVerifiedProfile(profile, "text")))
const visionProfiles = computed(() => profiles.value.filter(profile => (profile.source !== "managed-local" || profile === managedProfile.value) && isVerifiedProfile(profile, "vision")))
const managedProfile = computed(() => profiles.value.find(profile => profile.source === "managed-local" && (!local.value.model_id || profile.asset_id === local.value.model_id)))
const editableProfiles = computed(() => profiles.value.filter(profile => profile.source !== "managed-local"))

function normalize(config: LlmConfig): LlmConfig {
  return { ...JSON.parse(JSON.stringify(config)), cache: { translation: true, caption: true, ...config.cache }, local_fallback_enabled: config.local_fallback_enabled ?? true }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === "object" && !Array.isArray(value))
}

function sameValue(left: unknown, right: unknown): boolean {
  if (left === right) return true
  if (Array.isArray(left) && Array.isArray(right)) return left.length === right.length && left.every((value, index) => sameValue(value, right[index]))
  if (isRecord(left) && isRecord(right)) {
    const keys = Object.keys(left)
    return keys.length === Object.keys(right).length && keys.every(key => Object.hasOwn(right, key) && sameValue(left[key], right[key]))
  }
  return false
}

function mergeRuntimeConfig(baseline: LlmConfig, edited: LlmConfig, latest: LlmConfig): { config: LlmConfig; conflict: boolean } {
  let conflict = false
  function merge(base: unknown, local: unknown, server: unknown): unknown {
    if (sameValue(local, base)) return server
    if (sameValue(server, base) || sameValue(local, server)) return local
    if (isRecord(base) && isRecord(local) && isRecord(server)) {
      const value: Record<string, unknown> = {}
      for (const key of new Set([...Object.keys(base), ...Object.keys(local), ...Object.keys(server)])) {
        const merged = merge(base[key], local[key], server[key])
        if (merged !== undefined) value[key] = merged
      }
      return value
    }
    conflict = true
    return local
  }
  const baseProfiles = new Map(baseline.profiles.map(profile => [profile.id, profile]))
  const localProfiles = new Map(edited.profiles.map(profile => [profile.id, profile]))
  const serverProfiles = new Map(latest.profiles.map(profile => [profile.id, profile]))
  const profiles: LlmProfile[] = []
  for (const id of new Set([...serverProfiles.keys(), ...localProfiles.keys(), ...baseProfiles.keys()])) {
    const base = baseProfiles.get(id)
    const local = localProfiles.get(id)
    const server = serverProfiles.get(id)
    // A masked server key retains its display value when the secret changes.
    // Treat the key input and its server generation as one conflict unit.
    if (base && local && server && local.api_key !== base.api_key &&
      (server.secret_revision ?? 0) !== (base.secret_revision ?? 0)) conflict = true
    const profile = merge(base, local, server) as LlmProfile | undefined
    if (profile) profiles.push(profile)
  }
  const config: LlmConfig = {
    ...latest,
    profiles,
    routes: merge(baseline.routes, edited.routes, latest.routes) as LlmConfig["routes"],
    cache: merge(baseline.cache, edited.cache, latest.cache) as LlmConfig["cache"],
    local_fallback_enabled: merge(baseline.local_fallback_enabled, edited.local_fallback_enabled, latest.local_fallback_enabled) as boolean,
  }
  return { config: normalize(config), conflict }
}

async function reloadConfig() {
  const revision = generation
  try {
    await ElMessageBox.confirm(t("llm.runtimeConfigConflict"), { confirmButtonText: t("llm.reloadConfig"), cancelButtonText: t("llm.cancel"), type: "warning" })
  } catch { return }
  if (revision !== generation || !props.modelValue) return
  loading.value = true
  try {
    const config = await llmApi.config()
    if (revision !== generation) return
    draft.value = normalize(config)
    committed.value = JSON.stringify(draft.value)
    forgetNew()
    configConflict.value = false
    error.value = ""
    result.value = ""
    publishConfig(config)
  } catch (caught) {
    if (revision === generation) error.value = caught instanceof Error ? caught.message : String(caught)
  } finally {
    if (revision === generation) loading.value = false
  }
}

function close() {
  if (saving.value || testing.value || localBusy.value) return
  generation += 1
  stopMonitoring()
  draft.value = { version: 5, profiles: [], routes: {}, prompt_presets: [], cache: {} }
  forgetNew()
  emit("update:modelValue", false)
}

const providers = [
  { name: "OpenAI", endpoint: "https://api.openai.com/v1/chat/completions",
    models: ["gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol", "gpt-6.3-astra"] },
  { name: "Gemini", endpoint: "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    models: ["gemini-4-neon", "gemini-4-carbon"] },
  { name: "", endpoint: "", models: [] },
  { name: "local", endpoint: "", models: [] },
]
type Provider = typeof providers[number]
const provider = ref<Provider>()
const adding = ref(false)
const newId = ref("")
const pending = computed(() => draft.value.profiles.find(item => item.id === newId.value))
const localDraft = computed(() => pending.value?.source === "local-endpoint")
const needsKey = computed(() => Boolean(provider.value?.models.length && !pending.value?.api_key))
function localPreset(port: number) {
  if (!pending.value) return
  pending.value.endpoint = "http://127.0.0.1:" + port + "/v1"
  pending.value.api_key = ""
}
const existing = computed(() => editableProfiles.value.filter(item => item !== pending.value))

function forgetNew() {
  newId.value = ""
  adding.value = false
  provider.value = undefined
}

function discardNew() {
  draft.value.profiles = draft.value.profiles.filter(item => item.id !== newId.value)
  forgetNew()
}

function choose(item: Provider) {
  if (provider.value?.name === item.name) return
  discardNew()
  error.value = ""
  result.value = ""
  provider.value = item
  newId.value = "profile-" + Date.now()
  const model = item.models[0] ?? ""
  draft.value.profiles.push({ id: newId.value, name: model, endpoint: item.endpoint, model,
    source: item.name === "local" ? "local-endpoint" : "remote", capabilities: ["text", "vision"],
    languages: ["zh-CN", "en"], api_key: "", enabled: true, ready: false })
}

function languages(profile: LlmProfile, event: Event) {
  profile.languages = (event.target as HTMLInputElement).value.split(",").map(item => item.trim()).filter(Boolean)
}

function setReasoning(profile: LlmProfile, event: Event) {
  profile.metadata = { ...profile.metadata, reasoning_effort: (event.target as HTMLInputElement).value }
}

function reset() {
  forgetNew()
  draft.value = JSON.parse(committed.value)
  error.value = ""
  result.value = ""
}

async function save() {
  if (!loaded.value || configConflict.value || runtimeConfigBusy.value) return
  if (draft.value.profiles.some(profile => profile.source === "local-endpoint" && !isLoopback(profile.endpoint))) {
    error.value = t("llm.loopbackOnly")
    return
  }
  if (draft.value.profiles.some(profile => !profile.name.trim() || !profile.endpoint.trim() || !profile.model.trim() || !profile.capabilities.length || !profile.languages.length)) {
    error.value = t("llm.fieldsRequired")
    return
  }
  saving.value = true
  error.value = ""
  try {
    const addedId = newId.value
    // Save only fields this editor owns. Concurrent preset edits stay intact.
    const config = await llmApi.saveConfig({ revision: draft.value.revision, profiles: draft.value.profiles.map(profile => ({ ...profile, endpoint: chatEndpoint(profile.endpoint) })), routes: draft.value.routes, cache: draft.value.cache, local_fallback_enabled: draft.value.local_fallback_enabled })
    draft.value = normalize(config)
    committed.value = JSON.stringify(draft.value)
    result.value = t("settings.api.saved")
    publishConfig(config)
    forgetNew()
    saving.value = false
    const added = config.profiles.find(item => item.id === addedId)
    if (added) await test(added)
    if (!props.embedded && !error.value) close()
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : String(caught)
  } finally {
    saving.value = false
  }
}

async function test(profile: LlmProfile) {
  if (runtimeConfigBusy.value) return
  testing.value = profile.id
  error.value = ""
  result.value = ""
  try {
    await llmApi.connectionTest({ profile_id: profile.id })
    const config = await llmApi.config()
    draft.value = normalize(config)
    committed.value = JSON.stringify(draft.value)
    publishConfig(config)
    const capabilities = config.profiles.find(item => item.id === profile.id)?.verified_capabilities || []
    result.value = t("llm.testCapabilitiesPassed", { name: profile.name, capabilities: capabilities.map(value => t('llm.' + value)).join('、') })
    if (!capabilities.includes("vision")) result.value += ` ${t("llm.visionUnavailable")}`
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : String(caught)
  } finally {
    testing.value = ""
  }
}
watch(() => props.modelValue, async open => {
  const revision = ++generation
  stopMonitoring()
  forgetNew()
  loaded.value = false
  runtimeConfigBusy.value = false
  synchronizedRuntime = ""
  error.value = ""
  result.value = ""
  configConflict.value = false
  if (!open) {
    draft.value = { version: 5, profiles: [], routes: {}, prompt_presets: [], cache: {} }
    return
  }
  loading.value = true
  void loadLocal(revision)
  localTimer = setInterval(() => { void loadLocal(revision) }, 1200)
  try {
    const config = await llmApi.config()
    if (revision !== generation) return
    applyCachePolicy(config)
    draft.value = normalize(config)
    committed.value = JSON.stringify(draft.value)
    loaded.value = true
    await syncReadyRuntime(revision)
  } catch (caught) {
    if (revision === generation) error.value = caught instanceof Error ? caught.message : String(caught)
  } finally {
    if (revision === generation) loading.value = false
  }
}, { immediate: true })

</script>

<template>
  <component :is="embedded ? 'div' : ElDialog" :model-value="modelValue" :title="embedded ? undefined : t('llm.title')" width="min(800px, 96vw)" :close-on-click-modal="false" :before-close="close" @update:model-value="(value: boolean) => { if (!value) close() }">
    <div class="llm-settings">
      <p v-if="loading" role="status">{{ t("llm.loading") }}</p>
      <p v-if="error" role="alert" class="llm-error">{{ error }}</p>
      <p v-if="result" role="status">{{ result }}</p>
      <button v-if="configConflict" type="button" class="llm-reload-config" :disabled="loading || saving || Boolean(testing) || localBusy || runtimeConfigBusy" @click="reloadConfig">{{ t("llm.reloadConfig") }}</button>
      <fieldset :disabled="!loaded || loading || saving || Boolean(testing) || localBusy || configConflict">
        <section v-if="!existing.length || adding || pending" class="quick-api">
          <div class="provider-row" role="group" :aria-label="t('llm.provider')">
            <span>{{ t("llm.provider") }}</span>
            <button v-for="item in providers" :key="item.name" type="button" :aria-pressed="provider?.name === item.name" @click="choose(item)">{{ item.name === "local" ? t("llm.localServer") : item.name || t("llm.custom") }}</button>
          </div>
          <template v-if="pending">
            <div v-if="localDraft" class="local-services">
              <button type="button" @click="localPreset(11434)">Ollama</button>
              <button type="button" @click="localPreset(1234)">LM Studio</button>
              <button type="button" @click="localPreset(8080)">llama.cpp</button>
            </div>
            <label v-if="!provider?.models.length">{{ t("llm.endpoint") }}
              <input v-model.trim="pending.endpoint" :placeholder="localDraft ? 'http://127.0.0.1:11434/v1' : 'https://…/v1'" @input="pending.api_key = ''" />
            </label>
            <label>{{ localDraft ? t("llm.optionalKey") : 'API Key' }}<input :key="provider?.name" v-model.trim="pending.api_key" type="password" autocomplete="new-password" placeholder="API Key" /></label>
            <ProviderModelField :key="pending.id" :local="localDraft" :disabled="saving" :provider="provider" :endpoint="pending.endpoint" :credential="pending.api_key" :model-value="pending.model" fresh @update:model-value="pending.model = pending.name = $event" />
            <small>{{ t(localDraft ? "llm.localHelp" : "llm.sessionHint") }}</small>
          </template>
          <template v-else>
            <label>API Key<input type="password" disabled placeholder="API Key" /></label>
            <label>{{ t("llm.model") }}<select disabled><option>{{ t("llm.pickFirst") }}</option></select></label>
          </template>
          <div v-if="adding || pending" class="quick-actions">
            <button v-if="embedded && pending" type="button" class="quick-save llm-save" :disabled="runtimeConfigBusy || needsKey" @click="save">{{ t("llm.saveTest") }}</button>
            <button type="button" class="dismiss" @click="discardNew">{{ t("settings.api.reset") }}</button>
          </div>
        </section>
        <button v-else type="button" class="llm-add-profile" @click="adding = true">＋ {{ t("llm.add") }}</button>
        <details v-for="profile in existing" :key="profile.id" class="llm-profile-card" :data-profile-id="profile.id">
          <summary><strong>{{ profile.name || profile.id }}</strong><label class="llm-profile-enabled" @click.stop><input v-model="profile.enabled" type="checkbox" />{{ t("llm.enabled") }}</label></summary>
          <small v-if="profile.source !== 'managed-local'" class="endpoint-preview">{{ profile.endpoint }}</small>
          <label>API Key<input v-model="profile.api_key" type="password" autocomplete="new-password" :disabled="profile.source === 'managed-local'" /></label>
          <ProviderModelField v-model="profile.model" class="profile-model" :local="profile.source === 'local-endpoint'" :provider="providers.find(item => item.endpoint === profile.endpoint)" :endpoint="profile.endpoint" :credential="profile.api_key" :disabled="profile.source === 'managed-local'" />
          <details class="profile-options"><summary>{{ t("llm.advancedSettings") }}</summary>
          <div class="llm-profile-fields">
            <label>{{ t("llm.name") }}<input v-model="profile.name" class="llm-profile-name" /></label>
            <label>{{ t("llm.source") }}<select v-model="profile.source" :disabled="profile.source === 'managed-local'"><option value="remote">{{ t("llm.remote") }}</option><option value="local-endpoint">{{ t("llm.local") }}</option><option v-if="profile.source === 'managed-local'" value="managed-local">{{ t("llm.managed") }}</option></select></label>
            <label>{{ t("llm.endpoint") }}<input v-model="profile.endpoint" :disabled="profile.source === 'managed-local'" placeholder="https://…/v1" @input="profile.api_key = ''" /></label>
            <label>{{ t("llm.languages") }}<input :value="profile.languages.join(',')" @input="languages(profile, $event)" /></label>
            <label v-if="profile.capabilities.includes('text')">{{ t("llm.reasoning") }}<select class="llm-reasoning" :value="String(profile.metadata?.reasoning_effort ?? 'disabled')" :disabled="profile.source === 'managed-local'" @change="setReasoning(profile, $event)"><option value="disabled">{{ t("llm.reasoningDisabled") }}</option><option value="high">{{ t("llm.reasoningHigh") }}</option><option value="max">{{ t("llm.reasoningMax") }}</option></select></label>
          </div>
          </details>
          <p v-if="profile.verified_capabilities?.length" class="llm-detected-capabilities">{{ t("llm.capabilitiesDetected", { capabilities: profile.verified_capabilities.map(value => t('llm.' + value)).join('、') }) }}</p>
          <small v-if="dirty && !pending">{{ t("llm.saveBeforeTest") }}</small>
          <div class="llm-profile-actions">
            <button type="button" :disabled="dirty || !profile.enabled || runtimeConfigBusy" @click="test(profile)">{{ t("llm.test") }}</button>
            <button type="button" :disabled="profile.source === 'managed-local'" @click="draft.profiles = draft.profiles.filter(item => item.id !== profile.id)">{{ t("llm.remove") }}</button>
          </div>
        </details>
        <details class="llm-profile-card llm-managed-profile" :data-profile-id="managedProfile?.id">
          <summary><strong>{{ local.model_name || managedProfile?.name || t("tagger.caption.localRuntimeTitle") }}</strong><label class="llm-profile-enabled" @click.stop><input v-if="managedProfile" v-model="managedProfile.enabled" type="checkbox" /><input v-else type="checkbox" disabled />{{ t("llm.enabled") }}</label></summary>
          <ManagedVisionModel :key="local.model_id" :status="local" :busy="localBusy" :locked="!loaded || loading || saving || Boolean(testing) || runtimeConfigBusy" @action="manageLocal" />
        </details>
        <div v-if="!pending && (textProfiles.length || visionProfiles.length)" class="model-routes">
          <label v-if="textProfiles.length">{{ t("llm.translationRoute") }}<select v-model="draft.routes.translation"><option value="">{{ t("llm.auto") }}</option><option v-for="profile in textProfiles" :key="profile.id" :value="profile.id">{{ profile.name }}</option></select></label>
          <label v-if="visionProfiles.length">{{ t("llm.captionRoute") }}<select v-model="draft.routes.caption"><option value="">{{ t("llm.auto") }}</option><option v-for="profile in visionProfiles" :key="profile.id" :value="profile.id">{{ profile.name }}</option></select></label>
        </div>
        <details class="llm-advanced-settings">
          <summary>{{ t("llm.advancedSettings") }}</summary>
          <div class="llm-advanced-fields">
            <label><input v-model="draft.cache.translation" type="checkbox" class="llm-translation-cache" />{{ t("llm.translationCache") }}</label>
            <label><input v-model="draft.cache.caption" type="checkbox" class="llm-caption-cache" />{{ t("llm.captionCache") }}</label>
            <label><input v-model="draft.local_fallback_enabled" type="checkbox" class="llm-local-fallback" />{{ t("llm.localFallback") }}</label>
          </div>
          <slot />
        </details>
      </fieldset>
    </div>
    <div v-if="embedded && !pending" v-show="dirty" class="form-actions"><button type="button" class="primary-action llm-save" :disabled="!loaded || loading || saving || Boolean(testing) || localBusy || runtimeConfigBusy || configConflict" @click="save">{{ t("llm.save") }}</button><button type="button" class="secondary-action" :disabled="!loaded || loading || saving || Boolean(testing) || localBusy || runtimeConfigBusy || configConflict" @click="reset">{{ t("settings.api.reset") }}</button></div>
    <template v-if="!embedded" #footer><button type="button" class="llm-cancel" :disabled="saving || Boolean(testing) || localBusy" @click="close">{{ t("llm.cancel") }}</button><button type="button" class="primary-action llm-save" :disabled="needsKey || !loaded || loading || saving || Boolean(testing) || localBusy || runtimeConfigBusy || configConflict" @click="save">{{ pending ? t("llm.saveTest") : t("llm.save") }}</button></template>
  </component>
</template>

<style scoped>
.llm-settings { font-size: 14px; }
.llm-settings fieldset { margin: 0; gap: 0; grid-template-columns: minmax(0, 1fr); }
.quick-api { display: grid; gap: 18px; padding: 4px 0 24px; }
.provider-row { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
.local-services { display: flex; flex-wrap: wrap; gap: 8px; }
.local-services button { font-size: 13px; padding: 6px 10px; }
.local-services button:hover { color: var(--accent); }
.model-routes { display: grid; gap: 14px; grid-template-columns: repeat(auto-fit, minmax(min(210px, 100%), 1fr)); padding: 16px 0; border-top: 1px solid var(--border); }
.model-routes label { min-width: 0; font-weight: 500; font-size: 13px; }
.provider-row span { margin-right: auto; }
.provider-row button { border-color: transparent; background: var(--surface-inset); border-radius: 10px; padding: 7px 14px; }
.provider-row button[aria-pressed=true], .provider-row button:hover { color: var(--accent); background: var(--accent-soft); }
.quick-api label { gap: 7px; font-size: 14px; font-weight: 500; }
.quick-actions { display: flex; gap: 16px; align-items: center; }
.quick-actions .quick-save { background: var(--accent); color: white; border: none; border-radius: 10px; padding: 10px 16px; }
.quick-api input:not([type=checkbox]), .quick-api select { padding: 10px 12px; border-radius: 10px; box-sizing: border-box; }
.quick-api small, .profile-options { color: var(--text-soft); }
.quick-api .dismiss, .llm-settings .llm-add-profile { justify-self: start; color: var(--accent); background: transparent; border: 0; padding: 4px 0; }
.llm-settings .llm-add-profile { margin-bottom: 14px; }
.llm-settings .llm-profile-card, .llm-settings .llm-advanced-settings { border: none; border-top: 1px solid var(--border); border-radius: 0; padding: 15px 0; }
.llm-profile-card strong { font-weight: 500; }
.llm-profile-enabled, .profile-options { font-size: 13px; }
.endpoint-preview { display: block; overflow-wrap: anywhere; margin-bottom: 10px; }
.profile-model, .profile-options, .llm-profile-fields, .llm-advanced-settings > label { margin-top: 14px; }
summary { cursor: pointer; }
@media(max-width: 520px) {
  .provider-row span { width: 100%; }
  .provider-row button { flex: 1; padding-inline: 6px; }
}
</style>
