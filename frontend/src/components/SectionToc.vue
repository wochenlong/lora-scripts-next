<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from "vue"
import { useI18n } from "vue-i18n"

export interface TocSection { id: string; title: string; preview?: string[] }
const props = defineProps<{ sections: TocSection[] }>()
const { t } = useI18n()
const activeId = ref(props.sections[0]?.id ?? "")
const dismissed = ref(false)
let frame = 0

function sectionNode(id: string) {
  return document.getElementById("sec-" + id)
}

function navigate(id: string) {
  activeId.value = id
  dismissed.value = true
  const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches
  sectionNode(id)?.scrollIntoView({ behavior: reduced ? "instant" : "smooth", block: "start" })
}

function syncPosition() {
  frame = 0
  const bottom = window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 2 && window.scrollY > 0
  const line = Math.min(140, window.innerHeight * 0.2)
  let current = props.sections[0]?.id ?? ""
  for (const section of props.sections) {
    const node = sectionNode(section.id)
    if (!node) continue
    if (!bottom && node.getBoundingClientRect().top > line) break
    current = section.id
  }
  activeId.value = current
}

function scheduleSync() {
  if (!frame) frame = requestAnimationFrame(syncPosition)
}

onMounted(() => {
  syncPosition()
  window.addEventListener("scroll", scheduleSync, { passive: true })
  window.addEventListener("resize", scheduleSync)
})
watch(() => props.sections, syncPosition, { flush: "post" })
onBeforeUnmount(() => {
  if (frame) cancelAnimationFrame(frame)
  window.removeEventListener("scroll", scheduleSync)
  window.removeEventListener("resize", scheduleSync)
})
</script>

<template>
  <nav class="section-toc schema-toc" :aria-label="t('training.toc.title')" @keydown.esc="dismissed = true">
    <button
      v-for="section in sections"
      :key="section.id"
      type="button"
      class="toc-item"
      :aria-label="section.title"
      :aria-current="activeId === section.id ? 'location' : undefined"
      @mouseenter="dismissed = false"
      @focus="dismissed = false"
      @click="navigate(section.id)"
    >
      <i aria-hidden="true" />
      <span v-if="!dismissed" class="toc-preview" aria-hidden="true">
        <strong>{{ section.title }}</strong>
        <small v-if="section.preview?.length">{{ section.preview.join(" · ") }}</small>
      </span>
    </button>
  </nav>
</template>
