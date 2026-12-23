<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue"
import { ArrowRight, Download } from "@element-plus/icons-vue"
import { ElMessage } from "element-plus"
import { useI18n } from "vue-i18n"
import { tasksApi, trainLogStreamUrl, type TaskStatus } from "../api/tasks"
import { copyText } from "../utils/clipboard"

const props = defineProps<{ taskId: string; status: TaskStatus; compact?: boolean; failureLines?: string[] }>()
const { t } = useI18n()

const ERROR_RE = /\berror\b|\btraceback\b|out of memory|\boom\b/i
const PROBE_INTERVAL = 4000
const TAIL_INTERVAL = 2000

const query = ref("")
const open = ref(false)
let generation = 0
let disposed = false
const filtered = computed(() => {
  const needle = query.value.trim().toLowerCase()
  return needle ? lines.value.filter(line => line.toLowerCase().includes(needle)) : lines.value
})
function level(line: string) {
  if (ERROR_RE.test(line)) return "error"
  if (/warning|warn\b/i.test(line)) return "warning"
  return ""
}
const lines = ref<string[]>([])
const detectedError = ref(false)
const unavailable = ref(false)
const follow = ref(true)
const logBody = ref<HTMLElement>()
let eventSource: EventSource | undefined
let probeTimer: number | undefined
let tailTimer: number | undefined

const hasError = computed(() => props.status === "FAILED" || detectedError.value)
const logText = computed(() => lines.value.join("\n"))
const lastErrorIndex = computed(() => {
  for (let index = filtered.value.length - 1; index >= 0; index--) {
    if (ERROR_RE.test(filtered.value[index])) return index
  }
  return -1
})

function clearTimers() {
  if (probeTimer !== undefined) { window.clearInterval(probeTimer); probeTimer = undefined }
  if (tailTimer !== undefined) { window.clearInterval(tailTimer); tailTimer = undefined }
}

function closeStream() {
  eventSource?.close()
  eventSource = undefined
}

async function probe() {
  const token = generation
  try {
    const data = await tasksApi.logTail(props.taskId, 240)
    if (token !== generation) return
    lines.value = data.lines.slice(-5)
    unavailable.value = false
    if (data.lines.some((line) => ERROR_RE.test(line))) detectedError.value = true
    if (data.done && probeTimer !== undefined) { window.clearInterval(probeTimer); probeTimer = undefined }
  } catch {
    if (token !== generation) return
    unavailable.value = true
    if (probeTimer !== undefined) { window.clearInterval(probeTimer); probeTimer = undefined }
  }
}

function startProbe() {
  generation++
  clearTimers()
  closeStream()
  void probe()
  probeTimer = window.setInterval(probe, PROBE_INTERVAL)
}

function scrollToBottom() {
  if (!follow.value || !open.value) return
  void nextTick(() => {
    if (logBody.value) logBody.value.scrollTop = logBody.value.scrollHeight
  })
}

async function tailOnce() {
  const token = generation
  try {
    const data = await tasksApi.logTail(props.taskId, 1000)
    if (token !== generation) return
    unavailable.value = false
    lines.value = data.lines
    if (data.lines.some((line) => ERROR_RE.test(line))) detectedError.value = true
    scrollToBottom()
    if (data.done && tailTimer !== undefined) { window.clearInterval(tailTimer); tailTimer = undefined }
  } catch {
    if (token !== generation) return
    unavailable.value = true
    if (tailTimer !== undefined) { window.clearInterval(tailTimer); tailTimer = undefined }
  }
}

function startTailPoll() {
  clearTimers()
  void tailOnce()
  tailTimer = window.setInterval(tailOnce, TAIL_INTERVAL)
}

function startStream() {
  generation++
  closeStream()
  clearTimers()
  lines.value = []
  if (typeof EventSource === "undefined") { startTailPoll(); return }
  const source = new EventSource(trainLogStreamUrl(props.taskId))
  eventSource = source
  source.onmessage = (event) => {
    if (eventSource !== source) return
    try {
      const data = JSON.parse(event.data) as { text?: string; done?: boolean }
      if (data.done) { closeStream(); return }
      if (typeof data.text === "string") {
        lines.value.push(data.text)
        if (!detectedError.value && ERROR_RE.test(data.text)) detectedError.value = true
        scrollToBottom()
      }
    } catch {}
  }
  source.onerror = () => { if (eventSource === source) { closeStream(); startTailPoll() } }
}

function toggle() {
  open.value = !open.value
  if (open.value) startStream()
  else startProbe()
}

function onScroll() {
  const el = logBody.value
  if (!el) return
  follow.value = el.scrollTop + el.clientHeight >= el.scrollHeight - 8
}

function jumpToError() {
  const el = logBody.value
  if (!el || lastErrorIndex.value < 0) return
  follow.value = false
  const lineHeight = parseFloat(getComputedStyle(el).lineHeight) || 18
  el.scrollTop = Math.max(0, lastErrorIndex.value * lineHeight - el.clientHeight / 3)
}

async function copyLog() {
  try {
    await copyText(logText.value)
    ElMessage.success(t("tasks.log.copied"))
  } catch {
    ElMessage.error(t("tasks.log.copyFail"))
  }
}

const exporting = ref(false)
async function downloadLog() {
  if (exporting.value) return
  exporting.value = true
  const id = props.taskId
  try {
    // Read the retained buffer independently of the five-line preview and search.
    const snapshot = await tasksApi.logTail(id, 15000)
    if (id !== props.taskId || disposed) return
    const retained = open.value && lines.value.length > snapshot.lines.length ? lines.value : snapshot.lines
    const summary = !retained.length && !!props.failureLines?.length
    const output = summary ? props.failureLines! : retained
    if (!output.length) {
      ElMessage.info(t("tasks.log.empty"))
      return
    }
    const blob = new Blob(["\uFEFF", output.join("\r\n"), "\r\n"], { type: "text/plain;charset=utf-8" })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement("a")
    anchor.href = url
    anchor.download = `train-log-${id}${summary ? "-summary" : ""}.txt`
    anchor.click()
    window.setTimeout(URL.revokeObjectURL.bind(URL, url), 1000)
    if (summary) ElMessage.info(t("tasks.log.summaryOnly"))
    else if (snapshot.total > output.length) ElMessage.info(t("tasks.log.partial", { n: output.length }))
  } catch {
    if (!disposed) ElMessage.error(t("tasks.log.exportFailed"))
  } finally {
    exporting.value = false
  }
}

watch(() => props.taskId, () => {
  open.value = false
  query.value = ""
  lines.value = []
  detectedError.value = false
  unavailable.value = false
  follow.value = true
  startProbe()
}, { immediate: true })

onBeforeUnmount(() => { disposed = true; generation++; clearTimers(); closeStream() })
</script>

<template>
  <section class="task-log-panel" :class="{ open }">
    <header class="log-header" @click="toggle">
      <button type="button" class="log-toggle" :aria-expanded="open">
        <ArrowRight aria-hidden="true" />{{ t("tasks.log.title") }}
        <i v-if="hasError" class="log-alert" :title="t('tasks.log.errorBadge')"></i>
      </button>
      <button type="button" class="log-export" :disabled="exporting" :aria-busy="exporting" @click.stop="downloadLog">
        <Download aria-hidden="true" />{{ t("tasks.log.download") }}
      </button>
    </header>
    <pre v-if="compact && !open && lines.length" class="log-lines log-tail"><span v-for="(line, i) in lines" :key="i" :class="level(line)">{{ line }}</span></pre>
    <p v-else-if="compact && !open" class="log-hint">{{ t(unavailable ? "tasks.log.unavailable" : "tasks.log.empty") }}</p>
    <div v-if="open" class="log-body">
      <input v-model="query" type="search" class="task-search" :placeholder="t('tasks.searchLog')" :aria-label="t('tasks.searchLog')" @input="follow = false">
      <div class="log-toolbar">
        <button :class="{ active: follow }" @click.stop="follow = !follow; scrollToBottom()">{{ t("tasks.log.follow") }}</button>
        <button :disabled="lastErrorIndex < 0" @click.stop="jumpToError">{{ t("tasks.log.jumpToError") }}</button>
        <button :disabled="!lines.length" @click.stop="copyLog">{{ t("tasks.log.copy") }}</button>
        <span class="log-count">{{ t("tasks.log.count", { n: filtered.length }) }}</span>
      </div>
      <p v-if="unavailable" class="log-hint">{{ t("tasks.log.unavailable") }}</p>
      <p v-else-if="!filtered.length" class="log-hint">{{ t("tasks.log.empty") }}</p>
      <pre v-else ref="logBody" class="log-lines" @scroll.passive="onScroll"><span v-for="(line, i) in filtered" :key="i" :class="level(line)">{{ line }}</span></pre>
    </div>
  </section>
</template>
