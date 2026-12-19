<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { Radio, CheckCircle, RefreshCw } from 'lucide-vue-next'
defineProps<{ modes: Record<string, string> }>()
type Room = {
  room_id: string
  temperature_c: number
  relative_humidity_pct: number
  illuminance_lux: number
  occupancy: boolean
  light_level: number
  fan_on: boolean
  last_updated: string
  measured_power_w?: number | null
}
type Receipt = {
  command_id: string
  room_id: string
  latency_ms: number
  actual_state: { light_level: number; fan_on: boolean }
}
const names: Record<string, string> = { living_room: '客厅', bedroom: '卧室' }
const rooms = ref<Room[]>([]),
  policy = ref('cooperative'),
  error = ref(''),
  success = ref(''),
  busy = ref(false)
const receipts = ref<Receipt[]>([])
const form = ref({
  room_id: 'living_room',
  light_level: 0,
  fan_on: false,
  hold_seconds: 30,
})
const metrics = ref<{
  commands: number
  confirmed: number
  p95_ms: number | null
  measured_wh: Record<string, number | null>
  seconds: Record<string, number>
}>()
let timer: number
async function request(path: string, body?: unknown) {
  const res = await fetch(
    '/api/v1/' + path,
    body
      ? {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        }
      : { cache: 'no-store' },
  )
  const data = await res.json()
  if (!res.ok)
    throw Error(typeof data.detail === 'string' ? data.detail : '请检查输入')
  return data
}
async function refresh() {
  if (busy.value) return
  try {
    metrics.value = await request('device/metrics')
    const s = await request('status')
    if (s.data_source !== 'device') throw Error('未开启设备模式')
    rooms.value = s.rooms
    if (!success.value) error.value = ''
  } catch (e) {
    rooms.value = []
    error.value = String(e)
  }
}
async function submit(auto: boolean) {
  if (busy.value || !rooms.value.length) return
  busy.value = true
  error.value = ''
  success.value = ''
  try {
    const result = await request(
      auto ? 'commands/cycle' : 'commands',
      auto ? { policy: policy.value } : form.value,
    )
    const accepted = auto ? result.receipts : [result]
    receipts.value = [...accepted, ...receipts.value].slice(0, 10)
    success.value = auto
      ? '已确认 ' +
        accepted.length +
        ' 个命令。接管或拦截 ' +
        (2 - accepted.length) +
        ' 个房间。'
      : '手动命令已确认，接管 30 秒。'
  } catch (e) {
    error.value = String(e)
    success.value = '请检查节点与事件记录。'
  } finally {
    busy.value = false
    await refresh()
  }
}
onMounted(() => {
  refresh()
  timer = window.setInterval(refresh, 4000)
})
onUnmounted(() => clearInterval(timer))
</script>
<template>
  <section class="panel details">
    <div class="between">
      <h2><Radio />实物联调 · MQTT</h2>
      <button @click="refresh"><RefreshCw />刷新</button>
    </div>
    <p>
      此页会发送真实设备命令。每次只执行一轮，节点连续 30
      秒未收到新命令会关闭输出。功率一栏仅显示有效传感器读数。
    </p>
    <p v-if="error" class="notice">{{ error }}</p>
    <p v-if="success">{{ success }}</p>
    <div v-if="metrics">
      <p>
        最近 {{ metrics.commands }} 条已发命令，确认 {{ metrics.confirmed }} 条
        · P95 {{ metrics.p95_ms ?? '—' }} ms（网关到有效回执）
      </p>
      <p v-for="(value, id) in metrics.measured_wh" :key="id">
        {{ names[id] }} ·
        {{
          value === null
            ? '暂无连续功率采样'
            : value + ' Wh / ' + metrics.seconds[id] + ' 秒'
        }}
      </p>
    </div>
    <div class="scroll">
      <table>
        <thead>
          <tr>
            <th>节点</th>
            <th>当前温度</th>
            <th>照度</th>
            <th>占用</th>
            <th>灯光</th>
            <th>风扇</th>
            <th>功率</th>
            <th>上报时间</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in rooms" :key="r.room_id">
            <td>{{ names[r.room_id] }}</td>
            <td>{{ r.temperature_c.toFixed(1) }} °C</td>
            <td>{{ Math.round(r.illuminance_lux) }} lx</td>
            <td>{{ r.occupancy ? '有人' : '无人' }}</td>
            <td>{{ r.light_level }} 档</td>
            <td>{{ r.fan_on ? '开启' : '关闭' }}</td>
            <td>
              {{
                r.measured_power_w == null
                  ? '未采集'
                  : r.measured_power_w.toFixed(2) + ' W'
              }}
            </td>
            <td>{{ new Date(r.last_updated).toLocaleTimeString() }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="control">
      <select v-model="form.room_id" aria-label="设备房间">
        <option v-for="(name, id) in names" :key="id" :value="id">
          {{ name }}
        </option></select
      ><select v-model="form.light_level" aria-label="设备档位">
        <option v-for="v in [0, 1, 2, 3]" :key="v" :value="v">
          灯光 {{ v }} 档
        </option></select
      ><label>风扇<input type="checkbox" v-model="form.fan_on" /></label
      ><button :disabled="busy || !rooms.length" @click="submit(false)">
        发送手动命令
      </button>
    </div>
    <div class="control">
      <select v-model="policy" aria-label="单次推理策略">
        <option
          v-for="(m, k) in modes"
          :key="k"
          :disabled="k === 'timer'"
          :value="k"
        >
          {{ m }}
        </option></select
      ><button :disabled="busy || !rooms.length" @click="submit(true)">
        执行一轮控制
      </button>
    </div>
    <h2><CheckCircle />本次联调回执</h2>
    <p v-if="!receipts.length">尚未下发命令。</p>
    <div class="event" v-for="r in receipts" :key="r.command_id">
      {{ names[r.room_id] }} · {{ r.actual_state.light_level }} 档 · 风扇{{
        r.actual_state.fan_on ? '开启' : '关闭'
      }}<span>{{ r.latency_ms }} ms</span><small>{{ r.command_id }}</small>
    </div>
  </section>
</template>
<style scoped>
.control {
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
  margin: 25px 0;
}
input {
  width: 20px;
}
</style>
