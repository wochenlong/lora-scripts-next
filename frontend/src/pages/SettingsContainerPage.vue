<script setup lang="ts">
import { computed, ref } from "vue"
import { useI18n } from "vue-i18n"
import AboutPage from "./AboutPage.vue"
import AdvancedSettingsPage from "./AdvancedSettingsPage.vue"
import ApiSettingsPage from "./ApiSettingsPage.vue"
import ChangelogPage from "./ChangelogPage.vue"
import EnginesSettingsPage from "./EnginesSettingsPage.vue"
import UpdateSettingsPage from "./UpdateSettingsPage.vue"
import { SUPPORTED_LOCALES, getStoredLocale, setLocale, type AppLocale } from "../i18n"
import { getTheme, setTheme, type ThemeName } from "../utils/theme"
import {
  readPathPickerPreference,
  writePathPickerPreference,
  type PathPickerPreference,
} from "../utils/pathPickerPreference"

const props = defineProps<{ tab: "ui" | "engines" | "api" | "advanced" | "about" }>()
const { t } = useI18n()
const language = ref<AppLocale>(getStoredLocale())
const theme = ref<ThemeName>(getTheme())
const picker = ref(readPathPickerPreference())

function changePicker(value: PathPickerPreference) {
  writePathPickerPreference(value)
  picker.value = value
}

const tabs = computed(() => [
  { key: "ui", to: "/settings/ui", label: t("settings.nav.ui") },
  { key: "engines", to: "/settings/engines", label: t("settings.nav.engines") },
  { key: "api", to: "/settings/api", label: t("settings.nav.api") },
  { key: "advanced", to: "/settings/advanced", label: t("settings.nav.advanced") },
  { key: "about", to: "/settings/about", label: t("settings.nav.about") },
] as const)

function changeLanguage(value: AppLocale) {
  language.value = value
  setLocale(value)
}

function changeTheme(value: ThemeName) {
  theme.value = value
  setTheme(value)
}

</script>

<template>
  <div class="settings-page">
    <header class="settings-page-header">
      <h1>{{ t("settings.title") }}</h1>
    </header>
    <div class="settings-body">
      <nav class="settings-nav" :aria-label="t('settings.navAria')">
        <RouterLink v-for="item in tabs" :key="item.key" :to="item.to" class="settings-nav-link" :aria-current="props.tab === item.key ? 'page' : undefined" :class="{ active: props.tab === item.key }">{{ item.label }}</RouterLink>
      </nav>
      <main class="settings-content">
        <template v-if="props.tab === 'ui'">
          <section class="settings-card general-preferences">
            <h2>{{ t("settings.nav.ui") }}</h2>
            <label class="settings-field">{{ t("settings.ui.language") }}
              <select :value="language" @change="changeLanguage(($event.target as HTMLSelectElement).value as AppLocale)">
                <option v-for="locale in SUPPORTED_LOCALES" :key="locale.value" :value="locale.value">{{ locale.label }}</option>
              </select>
            </label>
            <div class="settings-field">
              <span class="settings-field-label">{{ t("settings.ui.theme") }}</span>
              <div class="segmented theme-switch" role="group" :aria-label="t('settings.ui.theme')">
                <button :class="{ active: theme === 'light' }" @click="changeTheme('light')">{{ t("settings.ui.themeLight") }}</button>
                <button :class="{ active: theme === 'dark' }" @click="changeTheme('dark')">{{ t("settings.ui.themeDark") }}</button>
              </div>
            </div>
            <div class="settings-field">
              <span class="settings-field-label">{{ t("settings.ui.pathPicker") }}</span>
              <div class="segmented picker-switch" :title="t('settings.ui.pathPickerHint')" role="group" :aria-label="t('settings.ui.pathPicker')">
                <button
                  v-for="value in (['auto', 'native', 'web'] as PathPickerPreference[])"
                  :key="value"
                  :data-testid="`path-picker-${value}`"
                  :class="{ active: picker === value }"
                  @click="changePicker(value)"
                >{{ t(`settings.ui.pathPickerOptions.${value}`) }}</button>
              </div>
            </div>
          </section>
        </template>
        <EnginesSettingsPage v-else-if="props.tab === 'engines'" />
        <ApiSettingsPage v-else-if="props.tab === 'api'" />
        <AdvancedSettingsPage v-else-if="props.tab === 'advanced'" />
        <template v-else>
          <UpdateSettingsPage />
          <details class="settings-fold" :open="$route?.hash === '#release-notes'">
            <summary>{{ t("settings.nav.changelog") }}</summary>
            <ChangelogPage />
          </details>
          <details class="settings-fold">
            <summary>{{ t("settings.update.howtoTitle") }}</summary>
            <p>{{ t("settings.update.desktop") }}</p>
            <p>{{ t("settings.update.manual") }}</p>
          </details>
          <details class="settings-fold" :open="$route?.hash === '#acknowledgements'">
            <summary>{{ t("about.creditsTitle") }}</summary>
            <AboutPage />
          </details>
        </template>
      </main>
    </div>
  </div>
</template>

<style scoped>
.settings-content:has(.update-center) { gap: 0; }
.update-center + .settings-fold { margin-top: 16px; }
.settings-fold > p { color: var(--text-soft); font-size: 14px; line-height: 1.7; margin: 0 0 14px; }
</style>
