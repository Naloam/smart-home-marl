<script setup lang="ts">
defineProps<{ kind: string }>()
</script>
<template>
  <svg
    viewBox="0 0 118 84"
    aria-hidden="true"
    fill="currentColor"
    stroke="currentColor"
    stroke-width="1.6"
    stroke-linejoin="round"
  >
    <g fill-opacity=".11">
      <g v-if="kind === '客厅'">
        <rect x="13" y="7" width="75" height="25" rx="5" />
        <path d="M20 32V14H81V32M40 14V32M61 14V32" />
        <rect x="31" y="40" width="44" height="18" rx="8" />
        <path d="M15 77V69H89V77ZM30 73H74" />
        <rect x="93" y="31" width="20" height="25" rx="6" />
      </g>
      <g v-else-if="kind === '卧室'">
        <rect x="27" y="6" width="64" height="72" rx="4" />
        <path d="M27 30H91V38H27ZM27 38L52 38L27 60Z" />
        <rect
          v-for="x in [32, 61]"
          :key="x"
          :x="x"
          y="12"
          width="24"
          height="13"
          rx="4"
        />
        <g v-for="x in [5, 96]" :key="x">
          <rect :x="x" y="7" width="17" height="17" rx="2" />
          <circle :cx="x + 8.5" cy="15.5" r="4.5" />
        </g>
      </g>
      <g v-else-if="kind === '厨房'">
        <path d="M6 6H112V28H29V77H6Z" />
        <rect x="69" y="10" width="30" height="14" rx="3" />
        <circle cx="17" cy="42" r="7" />
        <circle cx="17" cy="62" r="6" />
        <path d="M39 6V28M34 68H105V49H34Z" />
      </g>
      <g v-else-if="kind === '餐厅'">
        <rect x="13" y="25" width="92" height="34" rx="15" />
        <g v-for="x in [23, 50, 77]" :key="x">
          <rect :x="x" y="9" width="19" height="11" rx="4" />
          <rect :x="x" y="64" width="19" height="11" rx="4" />
        </g>
        <circle cx="59" cy="42" r="8" />
      </g>
      <g v-else>
        <path d="M9 8H107V36H9Z M32 14H74V19H32Z M39 24H67V32H39Z" />
        <rect x="38" y="42" width="32" height="24" rx="8" />
        <rect x="35" y="62" width="38" height="8" rx="4" />
        <circle cx="95" cy="22" r="6" />
        <path d="M9 36V76H25V36" />
      </g>
    </g>
  </svg>
</template>
