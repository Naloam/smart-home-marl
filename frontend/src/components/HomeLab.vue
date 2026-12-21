<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'
import { FlaskConical, X } from 'lucide-vue-next'

type Run = {
  wh: number
  switches: number
  worst: number | null
  average: number | null
  jain: number | null
  rooms: Record<string, number | null>
}
type Report = {
  budget: number
  minutes: number
  stress: boolean
  extra: number
  before: number
  after: number
  runs: Record<string, Run>
  changes: {
    id: string; name: string; before: number; after: number
    old_lux: number; new_lux: number; old_fan: boolean; new_fan: boolean
  }[]
}
type Schedule = { heater: string; washer: string; cost: number; load: number[]; peak: number }
type Shift = {
  cap: number; times: string[]; presence: number[]; deadline: string
  prices: number[]; first: Schedule | null; best: Schedule | null; choices: number
}
const props = defineProps<{
  home: { budget: number }
  policies: Record<string, string>
  disabled: boolean
}>()
const emit = defineEmits<{ opened: [boolean] }>()
const dialog = ref<HTMLDialogElement>()
const shift = ref(false)
const report = ref<Report>()
const task = ref<Shift>()
const stress = ref(true)
const minutes = ref(30)
const extra = ref(5)
const cap = ref(3000)
const deadline = ref(6)
const valley = ref(30)
const seed = ref(42)
const busy = ref(false)
const error = ref('')
const percent = (v: number | null) => v == null ? '—' : (v * 100).toFixed(1) + '%'
const options = computed(() => shift.value
  ? { cap: cap.value, deadline: deadline.value, valley: valley.value, seed: seed.value }
  : { minutes: minutes.value, extra: extra.value, stress: stress.value })
let controller: AbortController | undefined
async function run() {
  controller?.abort()
  const request = new AbortController()
  controller = request
  busy.value = true
  error.value = ''
  task.value = undefined
  report.value = undefined
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(options.value)) params.set(key, String(value))
  const endpoint = shift.value ? 'shift' : 'compare'
  try {
    const response = await fetch('/api/v2/lab/' + endpoint + '?' + params, {
      signal: request.signal,
      ...(shift.value ? {} : {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(props.home),
      }),
    })
    const data = await response.json()
    if (request.signal.aborted) return
    if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : '请检查实验参数')
    if (shift.value) task.value = data
    else report.value = data
  } catch (e) {
    if (!request.signal.aborted) error.value = e instanceof Error ? e.message : '实验失败'
  } finally {
    if (controller === request) busy.value = false
  }
}
function open() {
  emit('opened', true)
  dialog.value?.showModal()
  shift.value = false
  extra.value = Math.min(5, 600 - props.home.budget)
  run()
}
function close() {
  controller?.abort()
  emit('opened', false)
}
onUnmounted(close)
function download() {
  const data = shift.value ? { schedule: task.value } : { home: props.home, report: report.value }
  const href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
  const a = document.createElement('a')
  a.href = href
  a.download = shift.value ? '栖衡-错峰排程.json' : '栖衡-策略对照.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(href), 1000)
}
</script>

<template>
  <button :disabled="disabled" title="仅限纯仿真户型" @click="open"><FlaskConical />调度实验室</button>
  <Teleport to="body">
    <dialog ref="dialog" class="lab" aria-label="调度实验室" @close="close">
      <div class="between">
        <h2>调度实验室</h2>
        <button aria-label="关闭" @click="dialog?.close()"><X /></button>
      </div>
      <div class="bar">
        <button :aria-pressed="!shift" @click="shift = false; run()">公平调度与预算对照</button>
        <button :aria-pressed="shift" @click="shift = true; run()">预测与错峰用电</button>
        <button v-if="report || task" @click="download">导出 JSON</button>
      </div>
      <form class="bar" @submit.prevent="run">
        <template v-if="!shift">
          <label>时长
            <select v-model.number="minutes">
              <option v-for="n in [15, 30, 60]" :key="n" :value="n">{{ n }} 分钟</option>
            </select>
          </label>
          <label><input v-model="stress" type="checkbox" />中段预算减半</label>
          <label>单步追加 W
            <input v-model.number="extra" type="number" min="0"
              :max="Math.min(100, 600 - home.budget)" required />
          </label>
        </template>
        <template v-else>
          <label>上限 W <input v-model.number="cap" type="number" min="1000" max="6000" required /></label>
          <label>热水截止
            <select v-model.number="deadline">
              <option :value="4">20:00</option><option :value="6">21:00</option>
              <option :value="12">00:00</option>
            </select>
          </label>
          <label>谷价 分/度 <input v-model.number="valley" type="number" min="0" max="100" required /></label>
          <label>种子 <input v-model.number="seed" type="number" min="0" max="9999" required /></label>
        </template>
        <button class="primary" :disabled="busy">重新计算</button>
      </form>
      <p v-if="busy" role="status">正在计算…</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <template v-if="report">
        <h3>{{ report.minutes }} 分钟 · {{ report.budget }} W
          {{ report.stress ? ' / 中间三分之一时段减半' : ' / 恒定预算' }}</h3>
        <p>四份独立快照，共用起点和日照，历史缺口清零。各策略只接收自己的执行结果。导出的户型含成员昵称与偏好。</p>
        <div class="scroll">
          <table>
            <thead><tr><th>策略</th><th>最低房间均值</th><th>全屋均值</th>
              <th>Jain 指数</th><th>电量 Wh</th><th>切换次数</th></tr></thead>
            <tbody>
              <tr v-for="(r, key) in report.runs" :key="key" :class="{ accent: key === 'fair' }">
                <td>{{ policies[key] }}</td><td>{{ percent(r.worst) }}</td>
                <td>{{ percent(r.average) }}</td><td>{{ r.jain?.toFixed(3) ?? '—' }}</td>
                <td>{{ r.wh.toFixed(2) }}</td><td>{{ r.switches }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p>满足率取照明、通风中较低的一项。只统计有人且有适用需求的自动房间，先按时间再按房间平均。— 表示无有效值。</p>
        <h3>各区平均满足率 · 共享规则 / 公平协同</h3>
        <div v-for="room in report.changes" :key="room.id" class="meter">
          <span>{{ room.name }}</span>
          <div><i v-for="key in ['rule', 'fair']" :key="key"
            :style="{ width: (report.runs[key].rooms[room.id] ?? 0) * 100 + '%' }"></i></div>
          <span>{{ percent(report.runs.rule.rooms[room.id]) }} / {{ percent(report.runs.fair.rooms[room.id]) }}</span>
        </div>
        <h3>现在多给 {{ report.extra }} W，谁的设备会变化？</h3>
        <p>以公平协同从起点清零历史缺口后重新分配，实际用量 {{ report.before }} → {{ report.after }} W。只做单步预演。</p>
        <div class="scroll">
          <table>
            <thead><tr><th>房间</th><th>功率 W</th><th>照度 lx</th><th>风扇</th></tr></thead>
            <tbody><tr v-for="r in report.changes" :key="r.id"
              :class="{ accent: r.before !== r.after || r.old_fan !== r.new_fan }">
              <td>{{ r.name }}</td><td>{{ r.before }} → {{ r.after }}</td>
              <td>{{ r.old_lux }} → {{ r.new_lux }}</td>
              <td>{{ r.old_fan ? '开' : '关' }} → {{ r.new_fan ? '开' : '关' }}</td>
            </tr></tbody>
          </table>
        </div>
      </template>
      <template v-if="task">
        <h3>独立家电仿真 · 18:00 至次日 07:00 · {{ task.cap }} W</h3>
        <p>根据 14 晚合成记录估计每半小时的在家概率，预留背景功率。热水器 2 kW 连续 1 小时，{{ task.deadline }} 前完成。洗衣机 1 kW 连续 1.5 小时，次日 07:00 前完成。</p>
        <p>22:00 前每度 1 元，其后每度 {{ task.prices[8] }} 分。费用仅含两项任务，共 3.5 度。</p>
        <template v-if="task.best && task.first">
          <h3 class="accent">预计少付 {{ (task.first.cost - task.best.cost).toFixed(3) }} 元 · {{ task.choices }} 个可行组合</h3>
          <div class="scroll">
            <table>
              <thead><tr><th>安排</th><th>热水器</th><th>洗衣机</th><th>预计峰值</th><th>电费</th></tr></thead>
              <tbody><tr v-for="(item, index) in [task.first, task.best]" :key="index">
                <td>{{ index ? '最低电费' : '热水优先尽早启动' }}</td>
                <td>{{ item.heater }}</td><td>{{ item.washer }}</td>
                <td>{{ item.peak }} W</td><td>{{ item.cost.toFixed(3) }} 元</td>
              </tr></tbody>
            </table>
          </div>
          <h3>预计总负载 · 柱高为预算占比</h3>
          <div class="chart">
            <div v-for="(w, i) in task.best.load" :key="i"
              :title="task.times[i] + ' · ' + w + ' W · 在家概率 ' + percent(task.presence[i])"
              :style="{ height: w / task.cap * 100 + '%' }" :class="{ valley: i >= 8 }"></div>
          </div>
          <div class="between"><small>18:00</small><small>绿色为 22:00 后</small><small>07:00</small></div>
        </template>
        <p v-else role="alert">当前预算与截止时间无法同时满足。可以增加预算或延后热水截止时间。</p>
      </template>
      <p>仅作本地模拟。关闭后返回原户型，不向设备发送指令。</p>
    </dialog>
  </Teleport>
</template>

<style scoped>
.lab { width: min(920px, 96vw); text-align: left; color: #ecf4fc; }
.bar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin: 16px 0; }
.bar label { display: flex; align-items: center; gap: 6px; }
.bar input[type="number"] { width: 86px; }
.bar input[type="checkbox"] { width: auto; }
.lab p, .lab small { color: var(--muted); line-height: 1.65; }
.lab h3 { margin: 22px 0 8px; font-size: 16px; }
.lab .accent, .lab .accent td, .bar [aria-pressed="true"] { color: var(--mint); }
.lab [role="alert"] { color: #ffbb83; }
.scroll { overflow-x: auto; }
.lab table { min-width: 540px; width: 100%; }
.lab td, .lab th { white-space: nowrap; padding: 9px 7px; text-align: right; }
.lab td:first-child, .lab th:first-child { text-align: left; }
.meter { display: grid; grid-template-columns: minmax(56px, 16%) 1fr 126px; gap: 10px; font-size: 13px; align-items: center; margin-top: 10px; }
.meter span { overflow-wrap: anywhere; }
.meter i { display: block; height: 5px; border-radius: 4px; background: var(--blue); margin: 3px 0; }
.meter i + i, .chart .valley { background: var(--mint); }
.chart { height: 120px; display: flex; gap: 3px; align-items: end; border-block: 1px solid #42627a; }
.chart div { flex: 1; background: var(--blue); }
@media (max-width: 580px) { .lab { padding: 14px; } }
</style>
