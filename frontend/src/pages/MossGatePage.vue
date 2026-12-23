<script setup lang="ts">
import { useI18n } from "vue-i18n"
import TrainingPage from "./TrainingPage.vue"
defineProps<{ bare?: boolean }>()
const { t } = useI18n()
</script>

<template>
  <TrainingPage :title="t('training.schemas.moss-image-anima-lora.title')" :area="t('training.schemas.moss-image-anima-lora.area')" schema-name="moss-image-anima-lora" :bare="bare">
    <template #form-top>
      <slot name="form-top" />
      <p role="status">{{ t("training.retiredMoss") }}</p>
      <RouterLink to="/training?model=moss-image">{{ t("training.newMoss") }}</RouterLink>
    </template>
  </TrainingPage>
</template>
