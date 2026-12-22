<script setup lang="ts">
import { Brush, Camera, MagicStick, Picture, ArrowRight, More } from "@element-plus/icons-vue"
import { computed, onBeforeUnmount, ref, watch } from "vue"
import { useRouter } from "vue-router"
import { useI18n } from "vue-i18n"
import { ElMessageBox } from "element-plus"
import { enginesApi, type EngineStatus } from "../api/engines"
import { rememberSelection } from "../engines/prefs"
import { candidates, firstRunKey, savePendingSetup, suggest } from "../training/firstRun"
import { MODEL_PICKER_ORDER, type TrainingModel } from "../training/modules"

const emit = defineEmits<{ done: [] }>()
const { t } = useI18n()
const router = useRouter()
const presets = [
  ["moss-image", "style"], ["krea2", "general"], ["anima", "anime"], ["klein", "edit"],
] as const
const model = ref<TrainingModel>("moss-image")
const icons = [Brush, Camera, MagicStick, Picture]
const others = MODEL_PICKER_ORDER.filter(id => !presets.some(([modelId]) => modelId === id))
const step = ref<"mode" | "choose" | "more" | "review">("mode")
const lokr = ref(false)
const current = ref<EngineStatus>()
const checking = ref(false)
const working = ref(false)
const error = ref("")
const written = ref<number>()
const progress = ref<number>()
const phase = ref("")
const elapsed = ref(0)
let clock: number | undefined
watch(working, active => {
  clearInterval(clock)
  elapsed.value = 0
  if (active) {
    const start = Date.now()
    clock = window.setInterval(() => { elapsed.value = Math.floor((Date.now() - start) / 1000) }, 1000)
  }
})
onBeforeUnmount(() => clearInterval(clock))
let events: EventSource | undefined

function closeEvents() {
  events?.close()
  events = undefined
  written.value = undefined
  progress.value = undefined
  phase.value = ""
}

function follow(url: string | undefined, token: number) {
  if (!url || typeof EventSource === "undefined") return
  try {
    const stream = new EventSource(url)
    events = stream
    stream.onmessage = ({ data }) => {
      if (revision !== token || events !== stream) return
      try {
        const update = JSON.parse(data)
        if (update.type === "progress") {
          written.value = Number.isFinite(update.written_mib) ? update.written_mib : undefined
          progress.value = update.indeterminate || !Number.isFinite(update.percent)
            ? undefined : Math.max(0, Math.min(100, update.percent))
          const text = String(update.phase || update.message || "")
          phase.value = /audit|检查|审计/i.test(text) ? "audit"
            : /git |clone|source/i.test(text) ? "source"
            : /pip install/i.test(text) ? (/torch[><=]|torchvision/i.test(text) ? "torch" : "packages")
            : /python install|venv|^python$/i.test(text) ? "python" : "packages"
        }
        if (update.done || update.type === "done") stream.close()
      } catch { /* Ignore malformed events. Status polling remains authoritative. */ }
    }
  } catch { /* Polling also works without a stream. */ }
}

let revision = 0
let timer: number | undefined
const name = computed(() => current.value ? t("training.selector.engines." + current.value.id) : "")
const ready = computed(() => current.value?.state === "ready")
const label = computed(() => checking.value ? "checking" : working.value ? "preparing"
  : error.value ? "retry" : ready.value ? "enter" : "install")

function finish() {
  if (working.value && current.value) savePendingSetup(model.value, current.value.id)
  else savePendingSetup()
  try { localStorage.setItem(firstRunKey, "1") } catch { /* Session only */ }
  emit("done")
}

async function manage() {
  if (!await router.push("/settings/engines")) finish()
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

function monitor(status: EngineStatus, token: number, autoEnter: boolean, grace = 0, failures = 0) {
  if (token !== revision) return
  current.value = status
  if (status.featureEnabled && status.state === "ready") {
    working.value = false
    closeEvents()
    if (autoEnter) void enter()
    return
  }
  if (["installing", "auditing"].includes(status.state) || grace > 0) {
    working.value = true
    error.value = failures ? t("setup.reconnect") : ""
    timer = window.setTimeout(async () => {
      try {
        monitor(await enginesApi.status(status.id), token, autoEnter, grace - 1)
      } catch {
        if (token !== revision) return
        if (failures < 3) return monitor(status, token, autoEnter, grace, failures + 1)
        closeEvents()
        working.value = false
        error.value = t("setup.unavailable")
      }
    }, 2500 * (failures + 1))
    return
  }
  closeEvents()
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
    if (token !== revision) return
    savePendingSetup(model.value, status.id)
    void rememberSelection(model.value, status.id, "lora").catch(() => { /* Pending route still works offline. */ })
    follow(result.progressStream, token)
    monitor(result.status ?? { ...status, state: "installing" }, token, true, 4)
  } catch (reason) {
    if (token !== revision) return
    working.value = false
    error.value = reason instanceof Error ? reason.message : t("setup.unavailable")
  }
}

function choose(id: TrainingModel) {
  model.value = id
  lokr.value = false
  step.value = "review"
}

function back() {
  revision++
  clearTimeout(timer)
  closeEvents()
  error.value = ""
  step.value = step.value === "choose" ? "mode" : "choose"
}

watch([step, lokr], () => {
  if (step.value === "review") void check()
})
onBeforeUnmount(() => { revision++; clearTimeout(timer); closeEvents() })
</script>

<template>
  <main class="setup">
    <section>
      <svg class="brand-mark" viewBox="0 0 38 36" aria-hidden="true">
          <defs>
            <linearGradient id="trainer-mark" x2="0.72" y2="1">
              <stop stop-color="#f77da3" />
              <stop offset="1" stop-color="var(--brand-end)" />
            </linearGradient>
          </defs>
          <path fill="url(#trainer-mark)" d="M0 36V6Q0 0 6 0H10L29 23V0H38V30Q38 36 32 36H28L9 13V36Z" />
        </svg>
      <h1 v-if="step === 'mode'">{{ t("setup.start") }}</h1>
      <h1 v-else>{{ step === "review" ? t("training.selector.models." + model) : t(step === "more" ? "setup.more" : "setup.title") }}</h1>
      <div v-if="step === 'mode'" class="choices modes">
        <button class="guided" @click="step = 'choose'">
          <svg class="symbol" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" aria-hidden="true">
            <circle cx="12" cy="12" r="9.5" />
            <path d="M16.5 7.5 14 14l-6.5 2.5L10 10Z" />
          </svg>
          <span>{{ t("setup.guided") }}<small>{{ t("setup.guidedHint") }}</small></span>
          <ArrowRight class="arrow" aria-hidden="true" />
        </button>
        <button class="free" @click="finish">
          <svg class="symbol" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true">
            <path d="M3 7h9m6 0h3M3 17h3m6 0h9" />
            <circle cx="15" cy="7" r="3" /><circle cx="9" cy="17" r="3" />
          </svg>
          <span>{{ t("setup.free") }}<small>{{ t("setup.freeHint") }}</small></span>
          <ArrowRight class="arrow" aria-hidden="true" />
        </button>
      </div>
      <div v-else-if="step === 'choose'" class="choices">
        <button v-for="([id, purpose], i) in presets" :key="id" @click="choose(id)">
          <component :is="icons[i]" class="symbol" aria-hidden="true" />
          {{ t("setup." + purpose) }}
          <small>{{ t("training.selector.models." + id) }}</small>
          <ArrowRight class="arrow" aria-hidden="true" />
        </button>
        <button @click="step = 'more'">
          <More class="symbol" aria-hidden="true" />
          {{ t("setup.more") }}
          <ArrowRight class="arrow" aria-hidden="true" />
        </button>
      </div>
      <div v-else-if="step === 'more'" class="choices">
        <button v-for="id in others" :key="id" @click="choose(id)">
          {{ t("training.selector.models." + id) }}
          <ArrowRight class="arrow" aria-hidden="true" />
        </button>
      </div>
      <div v-else class="recommendation" aria-live="polite">
        <div v-if="model === 'moss-image'" class="network">
          <button v-for="type in ['LoRA', 'LoKr']" :key="type" :disabled="working" :aria-pressed="lokr === (type === 'LoKr')" @click="lokr = type === 'LoKr'">{{ type }}</button>
        </div>
        <div class="engine">
          <span>{{ t("training.selector.engine") }}</span>
          <strong>{{ name || t(checking ? "setup.checking" : "setup.unavailableShort") }}</strong>
        </div>
        <progress v-if="working" max="100" :value="progress" :aria-label="t('setup.preparing')" />
        <p v-if="working && phase && !error">{{ t("setup." + phase) }}{{ written == null ? "" : " · " + t("setup.written", { size: written }) }}{{ progress == null ? "" : " · " + progress + "%" }} · {{ Math.floor(elapsed / 60) }}:{{ String(elapsed % 60).padStart(2, "0") }}</p>
        <p v-else>{{ error || (checking ? "" : t(working ? "setup.wait" : ready ? "setup.reuse" : lokr ? "setup.experimental" : "setup.download")) }}</p>
        <button class="primary" :disabled="checking || working" @click="proceed">{{ t("setup." + label) }}</button>
      </div>
      <footer v-if="step !== 'mode'">
        <button v-if="!working" class="back" @click="back">{{ t("setup.back") }}</button>
        <button v-if="error && !working" @click="manage">{{ t("settings.engines.actions.manage") }}</button>
        <button class="skip" @click="finish">{{ t(working ? "setup.background" : "setup.skip") }}</button>
      </footer>
    </section>
  </main>
</template>

<style scoped>
.setup { min-height: 100vh; display: grid; place-items: center; padding: 36px 24px; background: var(--surface); color: var(--text); }
section { width: min(398px, 100%); text-align: center; }
.brand-mark { width: 32px; height: 30px; }
h1 { margin: 18px 0 30px; font-size: 25px; font-weight: 600; letter-spacing: -.02em; }
button { cursor: pointer; background: transparent; color: inherit; border: none; border-radius: 12px; padding: 0; font-size: 14px; }
button:disabled { cursor: default; opacity: .7; }
.choices button { display: flex; width: 100%; align-items: center; gap: 14px; min-height: 54px; padding: 0 15px; font-size: 15px; font-weight: 500; }
.choices button:is(:hover, :focus-visible) { background: var(--surface-inset); }
.symbol { width: 20px; color: var(--text-soft); }
.arrow { margin-left: auto; width: 14px; color: var(--text-faint); }
small { margin-left: auto; color: var(--text-faint); font-size: 13px; font-weight: 400; }
small + .arrow { margin-left: 0; }
.choices button:is(:hover, :focus-visible) .symbol, footer button:hover { color: var(--accent); }
footer { display: flex; justify-content: center; gap: 18px; margin-top: 22px; }
footer button { padding: 9px 10px; color: var(--text-soft); font-size: 13px; }
.modes button { min-height: 80px; text-align: left; gap: 18px; font-size: 16px; font-weight: 600; }
.modes .symbol { width: 23px; flex: none; }
.modes small { display: block; margin-top: 5px; color: var(--text-soft); line-height: 1.5; }
.network { display: inline-flex; padding: 3px; border-radius: 12px; background: var(--surface-inset); margin-bottom: 24px; }
.network button { padding: 6px 24px; border-radius: 9px; }
.network [aria-pressed=true] { color: var(--accent); background: var(--surface); box-shadow: 0 1px 4px #0001; }
.engine { display: flex; justify-content: space-between; gap: 12px; font-size: 15px; }
.engine span, p { color: var(--text-soft); }
p { margin: 12px 0 24px; min-height: 42px; font-size: 13px; line-height: 1.6; text-align: left; overflow-wrap: anywhere; }
progress { display: block; width: 100%; height: 5px; margin-top: 16px; accent-color: var(--accent); }
.primary { background: var(--text); color: var(--surface); min-height: 42px; padding: 0 26px; border-radius: 22px; }
</style>
