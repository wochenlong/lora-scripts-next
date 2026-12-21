<script setup lang="ts">
defineProps<{ name: string }>()
</script>

<template>
  <svg class="nav-glyph" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">
    <g v-if="name === 'home'">
      <path d="M3 10.6q0-1.6 1.3-2.6l5.6-4.4q2.1-1.7 4.2 0L19.7 8q1.3 1 1.3 2.6V17q0 4-4 4H7q-4 0-4-4Z" />
      <path class="detail" d="M9.5 16.8h5" stroke-width="2.3" />
    </g>
    <g v-else-if="name === 'training'">
      <path d="m13.4 4.2-1.4-.7-9.5 5 9.5 5 8.8-4.6M2.5 13l9.5 5 9.5-5M4.5 18.5l7.5 3.6 7.5-3.6" />
      <path class="detail" d="M18.5 1q.6 3.5 4 4-3.4.6-4 4-.6-3.4-4-4 3.4-.5 4-4Z" fill="currentColor" stroke-width=".8" />
    </g>
    <g v-else-if="name === 'dataset'">
      <rect x="3" y="3.5" width="18" height="17" rx="4.5" />
      <path d="m3.6 18 4.3-4.5q1.5-1.5 3 0l1.8 1.8 3.6-4q1.3-1.5 2.8 0L21 13.2" />
      <circle class="detail" cx="9" cy="9" r="2" fill="currentColor" stroke="none" />
    </g>
    <g v-else-if="name === 'tasks'">
      <path d="M20.8 10a9 9 0 1 1-7-6.8M12 7.7V12l3.1 2.1" />
      <circle class="detail" cx="18.7" cy="5.3" r="2.15" fill="currentColor" stroke="none" />
    </g>
    <g v-else>
      <path d="M3 7.5h8m6 0h4M3 16.5h4m6 0h8" />
      <circle class="detail" cx="14" cy="7.5" r="3" />
      <circle cx="10" cy="16.5" r="3" />
    </g>
  </svg>
</template>

<style scoped>
.nav-glyph { flex: none; color: var(--text-soft); }
.detail { color: var(--accent); }
.nav-link.active .nav-glyph { color: var(--accent); }
.nav-link.active .detail { color: #e872a4; }

@media (prefers-reduced-motion: no-preference) {
  .nav-glyph { transition: transform .18s ease; }
  .nav-link:hover .nav-glyph { transform: translateY(-1px); }
}
</style>
