<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from "vue"
import { Right, TopRight } from "@element-plus/icons-vue"
import { useI18n } from "vue-i18n"

const { t } = useI18n()

const slides = [
  { id: "launcher", label: "Next Trainer", to: "/training" },
  { id: "release", label: "Release Notes", to: "/settings/about#release-notes" },
  { id: "modelscope", label: "ModelScope", href: "https://www.modelscope.cn/models" },
] as const

const active = ref(0)
const paused = ref(false)
let timer: ReturnType<typeof setInterval> | undefined

function go(index: number) {
  const total = slides.length
  if (total <= 0) return
  active.value = ((index % total) + total) % total
}

function next() {
  go(active.value + 1)
}

function prev() {
  go(active.value - 1)
}

function startAutoplay() {
  stopAutoplay()
  if (slides.length < 2) return
  timer = setInterval(() => {
    if (!paused.value) next()
  }, 7000)
}

function stopAutoplay() {
  if (timer !== undefined) {
    clearInterval(timer)
    timer = undefined
  }
}

onMounted(startAutoplay)
onBeforeUnmount(stopAutoplay)
</script>

<template>
  <div class="home-page">
    <section
      class="home-showcase"
      :aria-label="t('home.carouselAria')"
      @mouseenter="paused = true"
      @mouseleave="paused = false"
      @focusin="paused = true"
      @focusout="paused = false"
    >
      <div class="hero-carousel">
        <div class="hero-track" :style="{ transform: `translateX(-${active * 100}%)` }">
          <article
            v-for="(slide, index) in slides"
            :key="slide.id"
            class="hero-slide"
            :data-kind="slide.id"
            :inert="active !== index"
          >
            <div class="hero-copy">
              <span class="hero-label">{{ slide.label }}</span>
              <h1>{{ t(`home.${slide.id}.title`) }}</h1>
              <p>{{ t(`home.${slide.id}.text`) }}</p>
              <RouterLink v-if="'to' in slide" class="hero-link" :to="slide.to">
                {{ t(`home.${slide.id}.cta`) }} <Right aria-hidden="true" />
              </RouterLink>
              <a v-else class="hero-link" :href="slide.href" target="_blank" rel="noopener noreferrer">
                {{ t("home.modelscope.cta") }} <TopRight aria-hidden="true" />
              </a>
            </div>
            <div class="hero-art" aria-hidden="true">
              <div class="hero-orbit" />
              <div v-if="slide.id === 'launcher'" class="mini-window">
                <div class="mini-titlebar"><span>☼</span><span>− &nbsp; ×</span></div>
                <svg width="38" height="36" viewBox="0 0 38 36">
                  <defs>
                    <linearGradient id="hero-n" x2="0.72" y2="1">
                      <stop stop-color="#f77da3" />
                      <stop offset="1" stop-color="#9969ae" />
                    </linearGradient>
                  </defs>
                  <path fill="url(#hero-n)" d="M0 36V6Q0 0 6 0H10L29 23V0H38V30Q38 36 32 36H28L9 13V36Z" />
                </svg>
                <strong>Next Trainer</strong>
                <span class="mini-play">▶</span>
              </div>
              <div v-else-if="slide.id === 'release'" class="release-stack">
                <div class="release-sheet">
                  <svg viewBox="0 0 64 64" fill="currentColor">
                    <path d="M26 5Q29 26 48 29Q29 32 26 54Q23 32 4 29Q23 26 26 5M51 2Q52 12 62 13Q52 15 51 24Q49 15 40 13Q49 12 51 2" />
                  </svg>
                  <i /><i /><i />
                </div>
              </div>
              <svg v-else class="model-stack" viewBox="0 0 280 270">
                <defs>
                  <linearGradient id="slab" x2="1" y2=".5">
                    <stop stop-color="#bdacf8" /><stop offset="1" stop-color="#7589d7" />
                  </linearGradient>
                  <path id="layer" d="M26 130Q15 123 28 116L129 65Q140 59 151 65L252 116Q265 123 254 130L151 183Q140 189 129 183Z" />
                </defs>
                <g stroke="white" stroke-width="1.5">
                  <use href="#layer" y="58" fill="url(#slab)" />
                  <use href="#layer" y="30" fill="#d2cafa" fill-opacity=".85" />
                  <use href="#layer" fill="#f5f6ff" fill-opacity=".85" />
                </g>
                <path d="M140 28V118M110 90L140 120L170 90" stroke="url(#slab)" stroke-width="15" stroke-linecap="round" stroke-linejoin="round" fill="none" />
              </svg>
            </div>
          </article>
        </div>
      </div>

      <div v-if="slides.length > 1" class="hero-controls">
        <button type="button" class="hero-nav" :aria-label="t('home.carouselPrev')" @click="prev">‹</button>
        <div class="hero-dots" role="tablist" :aria-label="t('home.carouselAria')">
          <button
            v-for="(slide, index) in slides"
            :key="slide.id"
            type="button"
            class="hero-dot"
            role="tab"
            :aria-selected="active === index"
            :aria-label="t('home.carouselDot', { n: index + 1 })"
            @click="go(index)"
          />
        </div>
        <button type="button" class="hero-nav" :aria-label="t('home.carouselNext')" @click="next">›</button>
      </div>
    </section>
    <footer class="home-credits">
      <RouterLink to="/settings/about#acknowledgements">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
          <path d="M12 20.5 4 13C-2 7 6 0 12 6.5 18 0 26 7 20 13Z" stroke-linejoin="round" />
        </svg>
        {{ t("home.viewCredits") }}
      </RouterLink>
    </footer>
  </div>
</template>
