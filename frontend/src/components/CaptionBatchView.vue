<script setup lang="ts">
import { computed, ref, watch } from "vue"
import { useI18n } from "vue-i18n"
import { ArrowLeft, ArrowRight, CopyDocument } from "@element-plus/icons-vue"
import { taggerApi, type CaptionJobStatus, type CaptionItemPreview } from "../api/tagger"
import CaptionJobProgress from "./CaptionJobProgress.vue"

const props = defineProps<{ status: CaptionJobStatus; busy: boolean }>()
const emit = defineEmits<{ close: []; copy: [text: string] }>()
const { t } = useI18n()
const cursor = ref(0)
const image = ref<CaptionItemPreview>()
const latest = ref<CaptionItemPreview>()
const unavailable = ref(false)
const index = computed(() => props.busy ? props.status.active_index ?? props.status.latest_index ?? 0 : cursor.value)
const recent = computed(() => props.busy && props.status.latest_index !== index.value ? props.status.latest_index : null)
const result = computed(() => recent.value != null ? latest.value : image.value)
const heading = computed(() => {
  if (props.busy) return props.status.phase === "cancelling" ? "stopping" : "processing"
  if (props.status.phase === "cancelled") return "cancelled"
  return props.status.phase === "error" || props.status.failed ? "incomplete" : "completed"
})

watch([() => props.status.job_id, () => props.busy], () => {
  cursor.value = props.status.latest_index ?? 0
}, { immediate: true })

watch([() => props.status.job_id, index, () => props.busy], async ([id, position], _, cleanup) => {
  image.value = undefined
  unavailable.value = false
  if (!id) return
  const controller = new AbortController()
  cleanup(() => controller.abort())
  try {
    const item = await taggerApi.captionItem(id, position, controller.signal)
    if (!controller.signal.aborted) image.value = item
  } catch {
    if (!controller.signal.aborted) unavailable.value = true
  }
}, { immediate: true })

watch([() => props.status.job_id, recent], async ([id, position], _, cleanup) => {
  latest.value = undefined
  if (!id || position == null) return
  const controller = new AbortController()
  cleanup(() => controller.abort())
  try {
    const item = await taggerApi.captionItem(id, position, controller.signal)
    if (!controller.signal.aborted) latest.value = item
  } catch { /* Keep progress visible when a previous image was removed. */ }
}, { immediate: true })

function step(delta: number) {
  cursor.value = (cursor.value + delta + props.status.total) % props.status.total
}
</script>

<template>
  <section class="tagger-trial batch-view">
    <div class="trial-heading">
      <strong>{{ t('tagger.batch.' + heading) }}</strong>
      <button v-if="!busy" class="inline-config-button" @click="emit('close')">{{ t("tagger.workspace.preview") }}</button>
    </div>
    <div class="batch-photo">
      <img v-if="image" :src="image.thumbnail" :alt="image.filename" />
      <span v-else>{{ unavailable ? t("tagger.batch.unavailable") : "…" }}</span>
      <template v-if="!busy && status.total > 1">
        <button :aria-label="t('tagger.batch.previous')" @click="step(-1)"><ArrowLeft /></button>
        <button :aria-label="t('tagger.batch.next')" @click="step(1)"><ArrowRight /></button>
      </template>
    </div>
    <div class="batch-file"><span>{{ image?.filename }}</span><span v-if="!busy">{{ index + 1 }} / {{ status.total }}</span></div>
    <CaptionJobProgress :status="status" compact />
    <div v-if="result?.caption" class="caption-preview">
      <div class="trial-heading">
        <strong>{{ recent != null ? t("tagger.batch.latest") + " · " + result.filename : t("tagger.caption.previewResult") }}</strong>
        <button class="trial-copy" :aria-label="t('tagger.workspace.copyResult')" :title="t('tagger.workspace.copyResult')" @click="emit('copy', result.caption)"><CopyDocument /></button>
      </div>
      <p>{{ result.caption }}</p>
    </div>
    <small v-else-if="!busy && image">{{ t(image.status === "error" ? "tagger.batch.failed" : "tagger.batch.noText") }}</small>
  </section>
</template>
