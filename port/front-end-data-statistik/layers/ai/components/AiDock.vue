<script setup lang="ts">
/**
 * Dock Jakpar AI di semua halaman (components/AiDock.tsx v2), dipasang di app.vue setara root layout
 * v2. Halaman /ai sudah menampilkan chat penuh; dock di sana membuat dua chat terbuka bersamaan, jadi
 * disembunyikan (dan percakapannya dilepas, seperti v2).
 */
const route = useRoute();
const tampil = computed(() => route.path !== "/ai" && !route.path.startsWith("/ai/"));
</script>

<template>
  <AiDockPanel v-if="tampil" />
</template>
