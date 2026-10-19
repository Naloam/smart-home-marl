<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'

import { fetchJson } from '@/api/client'
import RoomCard from '@/components/RoomCard.vue'
import type { EventsResponse, SystemStatus } from '@/types'

const REFRESH_INTERVAL_MS = 5000

const status = ref<SystemStatus | null>(null)
const events = ref<EventsResponse | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)
let timer: ReturnType<typeof setInterval> | null = null

async function refresh(): Promise<void> {
  try {
    status.value = await fetchJson<SystemStatus>('/api/v1/status')
    events.value = await fetchJson<EventsResponse>('/api/v1/events')
    error.value = null
  } catch (err) {
    error.value =
      err instanceof Error
        ? `无法连接后端 API(${err.message})。请确认后端已启动:uv run uvicorn backend.app.main:app --port 8000`
        : '无法连接后端 API。'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void refresh()
  timer = setInterval(() => void refresh(), REFRESH_INTERVAL_MS)
})

onUnmounted(() => {
  if (timer !== null) clearInterval(timer)
})
</script>

<template>
  <header class="page-header">
    <h1>智能家居多智能体控制台</h1>
    <span v-if="status?.data_source === 'mock'" class="banner banner-mock">
      ⚠ MOCK DATA — 当前展示的是后端模拟数据,不代表真实设备
    </span>
  </header>

  <p v-if="status" class="meta">
    系统模式:<strong>{{ status.system_mode }}</strong>
    · 控制策略:<strong>{{ status.policy_mode }}</strong>(演示占位)
  </p>

  <p v-if="loading" class="state">加载中…</p>

  <div v-else-if="error" class="state error">
    <p>{{ error }}</p>
    <button type="button" @click="refresh()">重试</button>
  </div>

  <template v-else-if="status">
    <div class="grid">
      <RoomCard v-for="room in status.rooms" :key="room.room_id" :room="room" />
    </div>

    <section class="events">
      <h2>最近事件</h2>
      <p v-if="events && events.events.length === 0" class="state">
        {{ events.note }}
      </p>
      <ul v-else-if="events">
        <li v-for="event in events.events" :key="event.event_id">
          <time>{{ new Date(event.timestamp).toLocaleTimeString() }}</time>
          <span class="event-type">{{ event.type }}</span>
          <span>{{ event.message }}</span>
        </li>
      </ul>
    </section>
  </template>

  <footer class="page-footer">
    <small>smart-home-marl 前端 · Vue 3 + TypeScript · 数据每 {{ REFRESH_INTERVAL_MS / 1000 }}s 刷新</small>
  </footer>
</template>

<style scoped>
.page-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}

h1 {
  font-size: 1.4rem;
  margin: 0;
}

.banner {
  padding: 4px 12px;
  border-radius: 8px;
  font-size: 0.85rem;
  font-weight: 600;
}

.banner-mock {
  color: #92400e;
  background: #fef3c7;
  border: 1px solid #f59e0b;
}

.meta {
  color: #4b5563;
}

.grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 16px;
}

.state {
  padding: 24px;
  text-align: center;
  color: #6b7280;
  background: #ffffff;
  border: 1px dashed #d1d5db;
  border-radius: 12px;
}

.error {
  color: #b91c1c;
  border-color: #f87171;
}

.error button {
  margin-top: 8px;
  padding: 6px 20px;
  border-radius: 8px;
  border: 1px solid #d1d5db;
  background: #ffffff;
  cursor: pointer;
}

.events {
  margin-top: 24px;
}

.events h2 {
  font-size: 1.1rem;
}

.events ul {
  list-style: none;
  padding: 0;
}

.events li {
  display: flex;
  gap: 12px;
  padding: 6px 0;
  border-bottom: 1px dashed #e5e7eb;
}

.event-type {
  font-weight: 600;
}

.page-footer {
  margin-top: 32px;
  text-align: center;
  color: #9ca3af;
}
</style>
