<script setup lang="ts">
import { computed } from 'vue'

import type { RoomStatus } from '@/types'
import { ROOM_NAMES } from '@/types'

const props = defineProps<{ room: RoomStatus }>()

const roomName = computed(() => ROOM_NAMES[props.room.room_id])
const isMock = computed(() => props.room.data_source === 'mock')
</script>

<template>
  <article class="room-card" :data-room="room.room_id">
    <header>
      <h2>{{ roomName }}</h2>
      <span v-if="isMock" class="badge badge-mock">MOCK DATA</span>
      <span v-else class="badge badge-device">设备数据</span>
    </header>

    <dl>
      <div class="row">
        <dt>温度</dt>
        <dd>{{ room.temperature_c.toFixed(1) }} °C</dd>
      </div>
      <div class="row">
        <dt>湿度</dt>
        <dd>{{ room.relative_humidity_pct.toFixed(0) }} %</dd>
      </div>
      <div class="row">
        <dt>照度</dt>
        <dd>{{ room.illuminance_lux.toFixed(0) }} lux</dd>
      </div>
      <div class="row">
        <dt>人体状态</dt>
        <dd :class="room.occupancy ? 'occupied' : 'vacant'">
          {{ room.occupancy ? '有人' : '无人' }}
        </dd>
      </div>
      <div class="row">
        <dt>灯光</dt>
        <dd>{{ room.light_level }} 档</dd>
      </div>
      <div class="row">
        <dt>风扇</dt>
        <dd>{{ room.fan_on ? '开' : '关' }}</dd>
      </div>
    </dl>

    <footer>
      <small>更新于 {{ new Date(room.last_updated).toLocaleTimeString() }}</small>
    </footer>
  </article>
</template>

<style scoped>
.room-card {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  padding: 16px;
  box-shadow: 0 1px 2px rgb(0 0 0 / 5%);
}

header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

h2 {
  margin: 0;
  font-size: 1.1rem;
}

.badge {
  font-size: 0.7rem;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  letter-spacing: 0.05em;
}

.badge-mock {
  color: #92400e;
  background: #fef3c7;
  border: 1px solid #f59e0b;
}

.badge-device {
  color: #065f46;
  background: #d1fae5;
  border: 1px solid #10b981;
}

dl {
  margin: 0;
}

.row {
  display: flex;
  justify-content: space-between;
  padding: 4px 0;
  border-bottom: 1px dashed #f3f4f6;
}

dt {
  color: #6b7280;
}

dd {
  margin: 0;
  font-variant-numeric: tabular-nums;
}

.occupied {
  color: #059669;
  font-weight: 600;
}

.vacant {
  color: #9ca3af;
}

footer {
  margin-top: 8px;
  color: #9ca3af;
}
</style>
