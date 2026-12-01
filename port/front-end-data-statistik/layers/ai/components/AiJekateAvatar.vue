<script setup lang="ts">
/**
 * Avatar Jakpar AI (features/ai/jekate-avatar.tsx v2) — maskot macan oranye.
 * Gambar di public/jekate.png (256px, transparan) dan jekate-96.png untuk ukuran kecil.
 */
const props = withDefaults(defineProps<{ size?: number }>(), { size: 32 });
const src = computed(() => (props.size <= 48 ? "/jekate-96.png" : "/jekate.png"));
</script>

<template>
  <img
    :src="src"
    alt=""
    aria-hidden="true"
    :width="size"
    :height="size"
    :style="{ width: `${size}px`, height: `${size}px`, objectFit: 'contain', display: 'block' }"
    draggable="false"
  />
</template>
