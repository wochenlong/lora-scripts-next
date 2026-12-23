<script setup lang="ts">
import { useI18n } from "vue-i18n"

const { t } = useI18n()

const credits = [
  {
    name: "kohya-ss / sd-scripts",
    href: "https://github.com/kohya-ss/sd-scripts",
    noteKey: "about.credits.kohya",
  },
  {
    name: "sorryhyun / anima_lora",
    href: "https://github.com/sorryhyun/anima_lora",
    noteKey: "about.credits.animaFast",
  },
  {
    name: "KohakuBlueleaf / LyCORIS",
    href: "https://github.com/KohakuBlueleaf/LyCORIS",
    noteKey: "about.credits.lycoris",
  },
  {
    name: "SmilingWolf / WD Tagger",
    href: "https://huggingface.co/SmilingWolf/wd-v1-4-convnextv2-tagger-v2",
    noteKey: "about.credits.tagger",
  },
  {
    name: "shigma / schemastery",
    href: "https://github.com/shigma/schemastery",
    noteKey: "about.credits.schemastery",
  },
  { name: "kohya-ss / musubi-tuner", href: "https://github.com/kohya-ss/musubi-tuner", noteKey: "about.credits.musubi" },
  { name: "ostris / ai-toolkit", href: "https://github.com/ostris/ai-toolkit", noteKey: "about.credits.toolkit" },
  { name: "ModelScope / DiffSynth-Studio", href: "https://github.com/modelscope/DiffSynth-Studio", noteKey: "about.credits.diffsynth" },
  { name: "KohakuBlueleaf / KohakuMossTrainer", href: "https://github.com/KohakuBlueleaf/KohakuMossTrainer", noteKey: "about.credits.kohaku" },
  { name: "Qwen3.5-2B · Unsloth GGUF", href: "https://huggingface.co/unsloth/Qwen3.5-2B-GGUF", noteKey: "about.credits.vision" },
  { name: "ggml-org / llama.cpp", href: "https://github.com/ggml-org/llama.cpp", noteKey: "about.credits.runtime" },
] as const
</script>

<template>
  <article id="acknowledgements">
    <i18n-t keypath="about.lineageDesc" tag="p" scope="global">
      <template #akegarasu>
        <a href="https://github.com/Akegarasu/lora-scripts" target="_blank" rel="noreferrer">Akegarasu/lora-scripts</a>
      </template>
    </i18n-t>
    <ul class="about-credits">
      <li v-for="item in credits" :key="item.href">
        <a :href="item.href" target="_blank" rel="noreferrer">{{ item.name }}</a>
        <span>{{ t(item.noteKey) }}</span>
      </li>
    </ul>
    <p>
      <i18n-t keypath="about.creditsNotice" tag="span" scope="global">
        <template #notice>
          <a href="https://github.com/wochenlong/lora-scripts-next/blob/main/NOTICE.md" target="_blank" rel="noreferrer">NOTICE.md</a>
        </template>
        <template #license>
          <a href="https://github.com/wochenlong/lora-scripts-next/blob/main/LICENSE" target="_blank" rel="noreferrer">LICENSE</a>
        </template>
      </i18n-t>
    </p>
  </article>
</template>

<style scoped>
article { font-size: 13px; line-height: 1.65; color: var(--text-soft); }
article p { margin: 0 0 14px; }
article .about-credits { list-style: none; display: grid; padding: 0; margin: 0 0 14px; gap: 0; }
article .about-credits li { display: grid; grid-template-columns: minmax(0, 45%) minmax(0, 1fr); gap: 12px; padding: 10px 0; border: 0; border-bottom: 1px solid var(--border); background: transparent; border-radius: 0; overflow-wrap: anywhere; }
article a { color: var(--accent); text-decoration: none; }
article a:hover { text-decoration: underline; }
@media (max-width: 600px) {
  article .about-credits li { grid-template-columns: 1fr; gap: 2px; }
}
</style>
