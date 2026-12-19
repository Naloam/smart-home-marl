<script setup lang="ts">
import B from './Block.vue'
defineProps<{
  rooms: {
    level: number
    fan: boolean
    occupied: boolean | null
    name: string
    power: number
  }[]
}>()
const emit = defineEmits<{ open: [index: number] }>()
</script>
<template>
  <svg
    viewBox="0 0 720 452"
    class="home"
    role="img"
    aria-label="可交互双区域仿真户型，点击房间可调整设备"
  >
    <defs>
      <pattern id="grid" width="64" height="28.8" patternUnits="userSpaceOnUse">
        <path
          d="M0 14.4 32 0 64 14.4 32 28.8Z"
          fill="none"
          stroke="#5594b7"
          stroke-width=".6"
          opacity=".27"
        />
      </pattern>
      <pattern id="planks" patternUnits="userSpaceOnUse" width="21" height="19">
        <path
          d="M0 0V19"
          stroke="#dceafa"
          stroke-opacity=".15"
          stroke-width="2"
        />
      </pattern>
      <radialGradient id="light">
        <stop stop-color="#ffdc96" stop-opacity=".87" />
        <stop offset="1" stop-color="#ffae68" stop-opacity="0" />
      </radialGradient>
      <linearGradient id="glass" x2="0" y2="1">
        <stop stop-color="#5382bb" />
        <stop offset="1" stop-color="#203352" />
      </linearGradient>
      <linearGradient id="edge">
        <stop stop-color="#58ecc3" />
        <stop offset="1" stop-color="#77aafc" />
      </linearGradient>
      <g id="plant">
        <ellipse rx="16" ry="7" fill="#0004" />
        <path d="M-12 -18H12L9 0Q0 6 -9 0Z" fill="#d6c8aa" />
        <ellipse cy="-18" rx="12" ry="5" fill="#663f32" />
        <path
          d="M0 -15Q-26 -24 -18 -47Q0 -39 0 -15M1 -15Q0 -46 19 -51Q21 -26 1 -15"
          fill="#299782"
        />
        <path
          d="M0 -17Q-12 -45 0 -61Q14 -45 0 -17M0 -17Q6 -36 24 -32Q16 -14 0 -17M0 -17Q-18 -39 -24 -32Q-14 -17 0 -17"
          fill="#74cea1"
        />
      </g>
      <g id="lamp">
        <ellipse cy="-19" rx="42" ry="43" fill="url(#light)" />
        <path d="M0 0V-22" stroke="#bb9871" stroke-width="3" />
        <path d="M-12 -16L-8 -32H8L12 -16Q0 -11 -12 -16" fill="#ffe1a1" />
      </g>
    </defs>
    <rect width="720" height="452" fill="url(#grid)" />
    <g transform="translate(250 126)">
      <B :x="0" :y="0" :z="-16" :w="440" :d="220" :h="15" c="#263e53" />
      <path
        d="M-220 104 220 302 440 203"
        fill="none"
        stroke="url(#edge)"
        stroke-width="2"
      />
      <B :x="0" :y="0" :z="0" :w="440" :d="9" :h="108" c="#708196" />
      <B :x="0" :y="0" :z="0" :w="9" :d="220" :h="108" c="#506a7c" />
      <g transform="matrix(-1 .45 0 1 9 4)">
        <rect
          x="38"
          y="-94"
          width="131"
          height="70"
          fill="url(#glass)"
          stroke="#20364c"
          stroke-width="5"
        />
        <path
          d="M39 -24V-52H69V-68H94V-45H121V-61H145V-54H168V-24"
          fill="#223854"
        />
        <path
          d="M48 -46H56M75 -59H80M87 -50H91M110 -35H115M127 -54H134M149 -42H155"
          stroke="#ffe2a5"
          stroke-width="3"
        />
        <path
          d="M82 -95V-22M125 -95V-22M30 -21H178"
          stroke="#b8d5df"
          stroke-width="5"
        />
      </g>
      <g transform="matrix(1 .45 0 1 -9 4)">
        <rect
          v-for="x in [64, 113, 162, 310, 356]"
          :key="x"
          :x="x"
          y="-86"
          width="33"
          height="47"
          fill="#d7dfdb"
          stroke="#445766"
          stroke-width="4"
        />
        <circle
          v-for="x in [80, 129, 178, 326, 372]"
          :key="x"
          :cx="x"
          cy="-69"
          r="8"
          fill="#dca580"
        />
        <path
          v-for="x in [65, 114, 163, 311, 357]"
          :key="x"
          :d="'M' + x + ' -44l10 -17 8 6 8 -10 5 21Z'"
          fill="#377b7b"
        />
      </g>
      <g
        v-for="(room, i) in rooms"
        :key="i"
        :transform="'translate(' + i * 220 + ' ' + i * 99 + ')'"
        class="zone"
        @click="emit('open', i)"
      >
        <title>{{ room.name }} · {{ room.power }} W</title>
        <g transform="matrix(1 .45 -1 .45 0 0)">
          <rect
            x="9"
            y="9"
            width="211"
            height="211"
            :fill="i ? '#827578' : '#648088'"
          />
          <rect x="9" y="9" width="211" height="211" fill="url(#planks)" />
          <rect
            x="9"
            y="9"
            width="211"
            height="211"
            fill="url(#light)"
            :opacity="room.level * 0.3"
          />
          <rect
            x="41"
            y="46"
            width="148"
            height="142"
            rx="9"
            :fill="i ? '#baa591' : '#bbc9bf'"
          />
          <rect
            x="47"
            y="52"
            width="136"
            height="130"
            rx="6"
            fill="none"
            stroke="#fff8"
            stroke-width="2"
          />
        </g>
        <g v-if="!i">
          <use href="#plant" x="4" y="22" />
          <B :x="22" :y="53" :z="0" :w="60" :d="132" :h="20" c="#286779" />
          <B :x="18" :y="53" :z="20" :w="15" :d="132" :h="29" c="#43889b" />
          <g v-for="y in [61, 100, 139]" :key="y">
            <B :x="33" :y="y" :z="20" :w="48" :d="38" :h="9" c="#60a5ab" />
            <B :x="30" :y="y" :z="29" :w="12" :d="38" :h="16" c="#84b9be" />
          </g>
          <B
            v-for="y in [52, 177]"
            :key="y"
            :x="21"
            :y="y"
            :z="18"
            :w="61"
            :d="11"
            :h="22"
            c="#458696"
          />
          <B :x="100" :y="86" :z="0" :w="34" :d="59" :h="19" c="#936847" />
          <B :x="95" :y="81" :z="19" :w="44" :d="69" :h="5" c="#dab992" />
          <B :x="104" :y="94" :z="24" :w="17" :d="22" :h="3" c="#468484" />
          <B :x="112" :y="124" :z="24" :w="9" :d="9" :h="9" c="#f4e1c6" />
          <B :x="178" :y="49" :z="0" :w="30" :d="123" :h="22" c="#a77c5f" />
          <B :x="191" :y="64" :z="23" :w="6" :d="91" :h="51" c="#233947" />
          <use href="#plant" x="-41" y="160" />
        </g>
        <g v-else>
          <B :x="0" :y="9" :z="0" :w="9" :d="145" :h="82" c="#647886" />
          <B :x="0" :y="154" :z="0" :w="9" :d="66" :h="15" c="#647886" />
          <B :x="42" :y="23" :z="0" :w="127" :d="148" :h="20" c="#825e4e" />
          <B :x="42" :y="20" :z="0" :w="127" :d="9" :h="55" c="#ad8667" />
          <B :x="45" :y="29" :z="20" :w="121" :d="137" :h="12" c="#d8d7c9" />
          <B
            v-for="x in [51, 108]"
            :key="x"
            :x="x"
            :y="33"
            :z="32"
            :w="51"
            :d="29"
            :h="9"
            c="#fff1da"
          />
          <B :x="42" :y="70" :z="27" :w="127" :d="99" :h="10" c="#718caf" />
          <B :x="42" :y="72" :z="37" :w="127" :d="19" :h="3" c="#a6bbce" />
          <B :x="42" :y="134" :z="37" :w="127" :d="25" :h="2" c="#d8aa78" />
          <B :x="174" :y="29" :z="0" :w="30" :d="30" :h="27" c="#bf916c" />
          <use v-if="room.level" href="#lamp" x="145" y="78" />
          <use href="#plant" x="7" y="174" />
        </g>
        <path d="M0 4 211 99 0 194 -211 99Z" class="hit" />
        <g v-if="room.level" opacity=".5" pointer-events="none">
          <ellipse
            cx="0"
            cy="60"
            rx="135"
            ry="103"
            fill="url(#light)"
            :opacity="room.level * 0.33"
          />
        </g>
        <g transform="translate(0 -34)" pointer-events="none">
          <rect
            x="-68"
            y="-18"
            width="136"
            height="34"
            rx="10"
            fill="#0b2032"
            stroke="#70e5c0"
            stroke-opacity=".55"
          />
          <circle
            cx="-52"
            cy="-1"
            r="4"
            :fill="room.occupied ? '#5cf3c6' : '#7590a9'"
          />
          <text x="-40" y="4" font-size="15" fill="#fff">{{ room.name }}</text>
          <text x="54" y="4" font-size="15" text-anchor="end" fill="#70efca">
            {{ room.power }} W
          </text>
          <path d="M0 16V41" stroke="#bdece8" stroke-dasharray="4 3" />
          <circle cy="42" r="3" fill="#fff" />
        </g>
      </g>
    </g>
  </svg>
</template>
