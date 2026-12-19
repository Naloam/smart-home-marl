<script setup lang="ts">
const p = defineProps<{
  x: number
  y: number
  z: number
  w: number
  d: number
  h: number
  c: string
}>()
function point(i: number, j: number, k: number) {
  const a = p.x + i * p.w,
    b = p.y + j * p.d
  return a - b + ',' + ((a + b) * 0.45 - p.z - k * p.h)
}
</script>
<template>
  <g
    :fill="c"
    stroke="#101e2c"
    stroke-opacity=".17"
    stroke-width=".8"
    stroke-linejoin="round"
  >
    <polygon
      :points="
        [point(0, 1, 0), point(1, 1, 0), point(1, 1, 1), point(0, 1, 1)].join(
          ' ',
        )
      "
    />
    <polygon
      :points="
        [point(1, 0, 0), point(1, 1, 0), point(1, 1, 1), point(1, 0, 1)].join(
          ' ',
        )
      "
      style="filter: brightness(0.77)"
    />
    <polygon
      :points="
        [point(0, 0, 1), point(1, 0, 1), point(1, 1, 1), point(0, 1, 1)].join(
          ' ',
        )
      "
      style="filter: brightness(1.17)"
    />
  </g>
</template>
