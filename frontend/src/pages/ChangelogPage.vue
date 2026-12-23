<script setup lang="ts">
import { useI18n } from "vue-i18n"
import { releases } from "../content/releases"

const { locale, t } = useI18n()
</script>

<template>
  <div id="release-notes">
    <section v-for="entry in releases.slice(0, 2)" :key="entry.version">
      <strong>{{ entry.version }}</strong>
      <time v-if="entry.date">{{ entry.date }}</time>
      <ul>
        <li v-for="line in locale === 'en-US' && entry.english ? entry.english : entry.items" :key="line">{{ line }}</li>
      </ul>
    </section>
    <details>
      <summary>{{ t("settings.update.history") }}</summary>
      <section v-for="entry in releases.slice(2)" :key="entry.version">
        <strong>{{ entry.version }}</strong>
        <time>{{ entry.date }}</time>
        <ul><li v-for="line in entry.items" :key="line">{{ line }}</li></ul>
      </section>
    </details>
  </div>
</template>

<style scoped>
#release-notes { font-size: 13px; color: var(--text-soft); line-height: 1.7; padding-bottom: 16px; }
strong { font-size: 14px; color: var(--text); }
time { margin-left: 10px; }
ul { margin: 6px 0 18px; padding-left: 20px; }
summary { cursor: pointer; color: var(--accent); }
details[open] summary { margin-bottom: 12px; }
</style>
