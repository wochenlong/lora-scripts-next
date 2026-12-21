<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue"
import { useRouter } from "vue-router"
import { useI18n } from "vue-i18n"
import { ElMessageBox } from "element-plus"
import { enginesApi, type EngineStatus } from "../api/engines"
import { rememberSelection } from "../engines/prefs"
import { candidates, firstRunKey, suggest } from "../training/firstRun"
import { MODEL_PICKER_ORDER, type TrainingModel } from "../training/modules"

const emit = defineEmits<{ done: [] }>()
const { t } = useI18n()
const router = useRouter()
const presets = [
  ["moss-image", "style"], ["krea2", "general"], ["anima", "anime"], ["klein", "edit"],
] as const
const model = ref<TrainingModel>("moss-image")
const lokr = ref(false)
const current = ref<EngineStatus>()
const checking = ref(false)
const working = ref(false)
const error = ref("")
let revision = 0
let timer: number | undefined
const name = computed(() => current.value ? t("training.selector.engines." + current.value.id) : "")
const ready = computed(() => current.value?.state === "ready")
const label = computed(() => checking.value ? "checking" : working.value ? "preparing"
  : error.value ? "retry" : ready.value ? "enter" : "install")

function finish() {
  try { localStorage.setItem(firstRunKey, "1") } catch { /* Session only */ }
  emit("done")
}

async function enter() {
  if (!ready.value || !current.value) return
  const failure = await router.replace({ path: "/training", query: {
    model: model.value, engine: current.value.id, target: "lora",
  } })
  if (!failure) {
    void rememberSelection(model.value, current.value.id, "lora").catch(() => { /* Keep the route usable offline. */ })
    finish()
  }
}

function monitor(status: EngineStatus, token: number, autoEnter: boolean, grace = 0) {
  if (token !== revision) return
  current.value = status
  if (status.featureEnabled && status.state === "ready") {
    working.value = false
    if (autoEnter) void enter()
    return
  }
  if (["installing", "auditing"].includes(status.state) || grace > 0) {
    working.value = true
    timer = window.setTimeout(async () => {
      try {
        monitor(await enginesApi.status(status.id), token, autoEnter, grace - 1)
      } catch {
        if (token === revision) { working.value = false; error.value = t("setup.unavailable") }
      }
    }, 2500)
    return
  }
  working.value = false
  if (autoEnter || status.state !== "not_installed" || !status.featureEnabled)
    error.value = status.message || t("setup.unavailable")
}

async function check() {
  const token = ++revision
  clearTimeout(timer)
  checking.value = true
  working.value = false
  current.value = undefined
  error.value = ""
  const results = await Promise.allSettled(candidates(model.value, lokr.value).map(id => enginesApi.status(id)))
  if (token !== revision) return
  checking.value = false
  const best = suggest(results.flatMap(r => r.status === "fulfilled" ? [r.value] : []))
  if (best) monitor(best, token, false)
  else error.value = t("setup.unavailable")
}

async function proceed() {
  if (working.value || checking.value) return
  if (error.value || !current.value) return check()
  if (ready.value) return enter()
  const status = current.value
  const token = revision
  try {
    await ElMessageBox.confirm(t("settings.engines.confirm.install." + status.id), name.value, {
      confirmButtonText: t("setup.install"), cancelButtonText: t("training.importMsg.cancel"),
    })
  } catch { return }
  if (token !== revision || working.value) return
  working.value = true
  try {
    const result = await enginesApi.install(status.id)
    monitor(result.status ?? await enginesApi.status(status.id), token, true, 4)
  } catch (reason) {
    if (token !== revision) return
    working.value = false
    error.value = reason instanceof Error ? reason.message : t("setup.unavailable")
  }
}

watch(model, () => { lokr.value = false })
watch([model, lokr], check, { immediate: true })
onBeforeUnmount(() => { revision++; clearTimeout(timer) })
</script>

<template>
  <main class="setup">
    <section>
      <h1>{{ t("setup.title") }}</h1>
      <div class="choices">
        <button
          v-for="[id, purpose] in presets" :key="id" :disabled="working"
          :aria-pressed="model === id" @click="model = id">
          <strong>{{ t("setup." + purpose) }}</strong>
          {{ t("training.selector.models." + id) }}
        </button>
      </div>
      <div class="options">
        <label>{{ t("training.selector.model") }}
          <select v-model="model" :disabled="working">
            <option v-for="id in MODEL_PICKER_ORDER" :key="id" :value="id">{{ t("training.selector.models." + id) }}</option>
          </select>
        </label>
        <div v-if="model === 'moss-image'" class="network">
          <button
            v-for="type in ['LoRA', 'LoKr']" :key="type" :disabled="working"
            :aria-pressed="lokr === (type === 'LoKr')" @click="lokr = type === 'LoKr'">{{ type }}</button>
        </div>
      </div>
      <div class="recommendation" aria-live="polite">
        <div>
          <strong>{{ name || t(checking ? "setup.checking" : "training.selector.engine") }}</strong>
          <p>{{ error || t(working ? "setup.wait" : ready ? "setup.reuse" : lokr ? "setup.experimental" : "setup.download") }}</p>
        </div>
        <button class="primary" :disabled="checking || working" @click="proceed">{{ t("setup." + label) }}</button>
      </div>
      <button class="skip" @click="finish">{{ t(working ? "setup.background" : "setup.skip") }}</button>
    </section>
  </main>
</template>

<style scoped>
.setup { min-height: 100vh; display: grid; place-items: center; padding: 32px; background: var(--bg); color: var(--text-soft); }
section { width: min(700px, 100%); }
h1 { color: var(--text-title); font-size: 27px; font-weight: 600; margin: 0 0 28px; }
.choices { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
button, select { color: inherit; cursor: pointer; font-size: 14px; border: 1px solid var(--border); border-radius: 12px; background: var(--surface); padding: 10px 16px; }
button:disabled, select:disabled { cursor: default; opacity: .7; }
.choices button { text-align: left; padding: 22px 16px; border-radius: 17px; font-size: 13px; }
strong { display: block; font-size: 16px; font-weight: 600; color: var(--text-title); }
.choices strong { margin-bottom: 8px; }
button[aria-pressed=true], button:not(:disabled):hover { border-color: var(--accent); }
button[aria-pressed=true] { background: var(--accent-soft); }
button[aria-pressed=true] strong, .network [aria-pressed=true] { color: var(--accent); }
.options, .recommendation, label, .network { display: flex; align-items: center; gap: 10px; }
.options, .recommendation { justify-content: space-between; }
.options { margin: 20px 0; min-height: 44px; font-size: 14px; flex-wrap: wrap; }
.recommendation { border-top: 1px solid var(--border); padding-top: 24px; }
p { margin: 6px 0 0; font-size: 13px; line-height: 1.6; overflow-wrap: anywhere; }
.primary { background: var(--accent); color: white; border: 0; min-height: 42px; flex-shrink: 0; }
.skip { display: block; margin: 22px auto 0; border: 0; background: none; font-size: 13px; }
.skip:hover { color: var(--accent); }
@media (max-width: 700px) { .choices { grid-template-columns: repeat(2, 1fr); } }
</style>
