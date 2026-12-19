<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import {
  House,
  Activity,
  ShieldCheck,
  SlidersHorizontal,
  Pause,
  Play,
  RotateCcw,
  StepForward,
  ListTree,
  ChartNoAxesCombined,
  Lightbulb,
  Fan,
  Sofa,
  BedDouble,
  X,
  Download,
  ArrowRight,
  Zap,
  Sun,
  Thermometer,
  Droplets,
  ScanLine,
  Layers,
  Settings2,
  Expand,
} from 'lucide-vue-next'
import benchmark from './study.json'
import Devices from './components/Devices.vue'
import AdaptiveHome from './components/AdaptiveHome.vue'
const whole = ref(true)
const mirrored = ref(false)
const device = ref(false)
const panels = computed(() => [
  '双区实验',
  '策略对比',
  '事件记录',
  ...(device.value ? ['实物联调'] : []),
])

const labels: Record<string, string> = {
  cooperative: '协同调度',
  timer: '定时控制',
  rule_based: '独立规则',
  independent_q: '独立 Q 学习',
  qmix: 'QMIX',
  local_only: '局部神经网络',
  no_switch: 'QMIX 去切换惩罚',
}
import HomeScene from './components/HomeScene.vue'

type Room = {
  id: string
  name: string
  temp: number | null
  humidity: number | null
  lux: number | null
  target: number
  occupied: boolean | null
  level: number
  fan: boolean
  power: number
  want: number
  manual: boolean
  remaining: number
  reason: string
  fault: string
}
type Frame = {
  rooms: Room[]
  t: number
  load: number
  demand: number
  conflict: boolean
}
type Metrics = {
  energy_wh: number
  comfort_violation_rate: number | null
  light_deficit_rate: number | null
  device_switches: number
  conflicts: number
  adjusted: number
  rejected: number
  peak: number
  reward: number
  name: string
}
type Result = { frames: Frame[]; id: string; metrics: Metrics }
type Scenario = {
  id: string
  title: string
  focus: string
  duration: number
  split: string
}
type EventRow = {
  source: string
  event_id: string
  timestamp: string
  type: string
  message: string
}
const scenarios = ref<Scenario[]>([]),
  modes = ref<Record<string, string>>({})
const prefs = ref({
  fan_mode: 'auto',
  quiet_start: 0,
  quiet_end: 0,
  enabled: false,
  living_room: 330,
  bedroom: 300,
})
const setup = ref({
  scenario: 'evening',
  mode: 'cooperative',
  limit: 30,
  seed: 42,
})
const scene = computed(() =>
  scenarios.value.find((s) => s.id === setup.value.scenario)!,
)
const frames = ref<Frame[]>([]),
  f = computed(() => frames.value.at(-1)!)
const stats = ref<Metrics>(),
  results = ref<Metrics[]>([]),
  events = ref<EventRow[]>([])
const busy = ref(false),
  error = ref(''),
  running = ref(true),
  speed = ref(1),
  tab = ref(0)
const dialog = ref<HTMLDialogElement>(),
  selected = ref(0),
  form = ref({ room: '', level: 0, fan: false, minutes: 15 })
const draft = ref({ ...prefs.value }),
  seed = ref(42)
const done = computed(() => f.value?.t >= scene.value?.duration)
const suggestion = computed(() => {
  const recent = frames.value.slice(-30)
  if (!recent.length) return ''
  const room = recent.at(-1)!.rooms.find((r) => r.fault)
  if (room) return room.name + ' · ' + room.reason + '，可在事件记录查看详情。'
  const active = recent
    .at(-1)!
    .rooms.find(
      (r) => r.occupied && !r.manual && r.lux !== null && r.lux < r.target,
    )
  if (!active) return ''
  const seen = recent.map((row) => row.rooms.find((r) => r.id === active.id)!)
  let streak = 0
  for (const r of seen.reverse()) {
    if (!r.occupied || r.lux === null || r.lux >= r.target) break
    streak++
  }
  if (streak < 3) return ''
  return (
    active.name +
    '连续 ' +
    streak +
    ' 分钟有人且照度低于 ' +
    active.target +
    ' lx，建议临时提高灯光档位或调整预算。'
  )
})
const history = computed(() => frames.value.slice(-60))
const path = (k: 'load' | 'demand') =>
  history.value
    .map((a, i) =>
      [
        (i * 600) / Math.max(1, history.value.length - 1),
        100 - a[k] * 2.7,
      ].join(','),
    )
    .join(' ')
const pct = (n: number | null) =>
  n === null ? '—' : (n * 100).toFixed(1) + '%'
let id = '',
  timer: number
async function api(url: string, body?: unknown, method = 'POST') {
  const r = await fetch(
    '/api/v1/' + url,
    body === undefined
      ? {}
      : {
          method,
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        },
  )
  if (!r.ok) {
    const d = await r.json()
    throw Error(typeof d.detail === 'string' ? d.detail : '请检查输入范围')
  }
  return r.json()
}
async function perform(fn: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await fn()
  } catch (e) {
    running.value = false
    error.value = e instanceof Error ? e.message : '操作失败'
  } finally {
    busy.value = false
  }
}
function apply(r: Result) {
  id = r.id
  frames.value.push(...r.frames)
  stats.value = r.metrics
  if (done.value) running.value = false
}
const params = () => ({ ...setup.value, targets: prefs.value })
async function changeScene() {
  const previous = tab.value
  await restart()
  if (previous === 1 && !error.value) await navigate(1)
}
async function restart() {
  await perform(async () => {
    if (!scenarios.value.length) {
      const cat = await api('lab')
      scenarios.value = cat.scenarios
      modes.value = cat.modes
      device.value = cat.hardware
      prefs.value = { ...prefs.value, ...cat.preferences }
    }
    const r = await api('lab/start', params())
    frames.value = []
    running.value = true
    tab.value = 0
    results.value = []
    apply(r)
  })
}
async function step(count = 1, override?: typeof form.value) {
  await perform(async () => {
    const r = await api('lab/' + id + '/step', { count, override })
    apply(r)
    dialog.value?.close()
  })
}
function skip(count = 1) {
  running.value = false
  return step(count)
}
function open(i: number) {
  if (busy.value) return
  running.value = false
  selected.value = i
  if (i < 2) {
    const r = f.value.rooms[i]
    form.value = { room: r.id, level: r.level, fan: r.fan, minutes: 15 }
  } else {
    draft.value = { ...prefs.value }
    seed.value = setup.value.seed
  }
  dialog.value?.showModal()
}
async function save() {
  await perform(async () => {
    prefs.value = await api('preferences', draft.value, 'PUT')
    setup.value.seed = seed.value
    dialog.value?.close()
  })
  if (!error.value) await changeScene()
}
async function navigate(i: number) {
  if (busy.value) return
  whole.value = false
  tab.value = i
  if (i > 0) running.value = false
  if (i === 1)
    await perform(async () => {
      results.value = await api('lab/compare', params())
    })
  if (i === 2)
    await perform(async () => {
      events.value = (await api('events')).events
    })
}
function download() {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(
    new Blob(
      [
        JSON.stringify(
          {
            source: 'simulator',
            version: 'v1',
            ...params(),
            results: results.value,
            historicalBenchmark: benchmark,
          },
          null,
          2,
        ),
      ],
      { type: 'application/json' },
    ),
  )
  a.download = setup.value.scenario + '-seed' + setup.value.seed + '.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
function full() {
  if (document.fullscreenElement) document.exitFullscreen()
  else document.documentElement.requestFullscreen()
}
onMounted(async () => {
  await restart()
  timer = window.setInterval(() => {
    if (
      running.value &&
      !whole.value &&
      !busy.value &&
      !done.value &&
      tab.value === 0 &&
      !document.hidden
    )
      step(speed.value)
  }, 1600)
})
onUnmounted(() => clearInterval(timer))
</script>
<template>
  <header>
    <div class="shell top">
      <div class="brand">
        <div class="mark"><House :size="24" /><i /></div>
        栖衡 <small>HOME LAB</small>
      </div>
      <nav>
        <button :class="{ active: whole }" @click="whole = true">
          <House />全屋调度
        </button>
        <button
          v-for="(n, i) in panels"
          :key="n"
          :class="{ active: !whole && tab === i }"
          @click="navigate(i)"
        >
          <component :is="[Layers, ChartNoAxesCombined, ListTree, Zap][i]" />{{
            n
          }}
        </button>
      </nav>
      <div class="row">
        <span class="tag"
          ><b />
          {{
            whole
              ? mirrored
                ? '混合预演'
                : '本地仿真'
              : tab === 3
                ? '设备模式'
                : '本地仿真'
          }}</span
        ><button class="icon" title="全屏演示" @click="full"><Expand /></button>
      </div>
    </div>
  </header>
  <AdaptiveHome v-if="whole" @mirror="mirrored = $event" />
  <main v-else class="shell">
    <div v-if="error" class="error">
      {{ error }} <button @click="restart">重新运行</button>
    </div>
    <template v-if="f && stats">
      <Devices v-if="tab === 3" :modes="modes" />
      <div v-else class="toolbar">
        <div>
          <h1>
            {{ ['双区域协同控制', '同场景策略对比', '系统事件记录'][tab] }}
          </h1>
          <small v-if="tab !== 2"
            >场景集 v1　/　Seed {{ setup.seed }}　/　{{ scene.focus }}</small
          >
        </div>
        <div v-if="tab !== 2" class="row controls">
          <label
            ><ScanLine /><select
              v-model="setup.scenario"
              aria-label="仿真场景"
              :disabled="busy"
              @change="changeScene"
            >
              <option v-for="s in scenarios" :key="s.id" :value="s.id">
                {{ s.title }}
              </option>
            </select></label
          >
          <label v-if="!tab"
            ><Activity /><select
              v-model="setup.mode"
              aria-label="控制策略"
              :disabled="busy"
              @change="restart"
            >
              <option v-for="(m, k) in modes" :key="k" :value="k">
                {{ m }}
              </option>
            </select></label
          >
          <button title="偏好与种子" @click="open(2)"><Settings2 />偏好</button>
          <button
            class="primary"
            v-if="tab === 1"
            @click="download"
            :disabled="busy || !results.length"
          >
            <Download />导出结果
          </button>
        </div>
        <button v-else @click="navigate(2)"><RotateCcw />刷新</button>
      </div>
      <template v-if="!tab">
        <div class="dashboard">
          <section class="panel stage">
            <div class="stagebar row">
              <span class="tag"
                ><b :class="{ idle: !running }" />{{
                  done ? '已完成' : running ? '运行中' : '已暂停'
                }}</span
              ><small>第 {{ f.t }} / {{ scene.duration }} 分钟</small>
            </div>
            <HomeScene :rooms="f.rooms" @open="open" />
            <div class="play row">
              <button class="icon" title="重新运行" @click="restart">
                <RotateCcw />
              </button>
              <button
                class="primary"
                @click="done ? restart() : (running = !running)"
              >
                <Pause v-if="running" /><Play v-else />{{
                  done ? '重播' : running ? '暂停' : '继续'
                }}
              </button>
              <button
                title="下一分钟"
                class="icon"
                @click="skip()"
                :disabled="done || busy"
              >
                <StepForward />
              </button>
              <select v-model="speed" aria-label="播放速度">
                <option v-for="v in [1, 3, 10, 30]" :key="v" :value="v">
                  {{ v }}×
                </option>
              </select>
              <div class="track">
                <i :style="{ width: (f.t / scene.duration) * 100 + '%' }" />
              </div>
              <button class="jump" :disabled="done || busy" @click="skip(10)">
                +10 分钟
              </button>
            </div>
          </section>
          <div class="side">
            <section class="panel power">
              <div class="between">
                <h2><Zap />共享功率</h2>
                <span class="safe"><ShieldCheck />未超限</span>
              </div>
              <div class="between watts">
                <div>
                  <strong>{{ f.load }}</strong> / {{ setup.limit }} W
                </div>
                <label
                  >预算<select
                    v-model="setup.limit"
                    :disabled="busy"
                    @change="restart"
                    aria-label="共享功率预算"
                  >
                    <option
                      v-for="v in [17, 20, 24, 26, 30]"
                      :key="v"
                      :value="v"
                    >
                      {{ v }} W
                    </option>
                  </select></label
                >
              </div>
              <div class="meter">
                <i
                  v-for="r in f.rooms"
                  :key="r.id"
                  :style="{ width: (r.power / setup.limit) * 100 + '%' }"
                />
              </div>
              <div class="legend">
                <span v-for="r in f.rooms" :key="r.id"
                  >{{ r.name }} {{ r.power }} W</span
                ><small>可用 {{ setup.limit - f.load }} W</small>
              </div>
              <div class="verdict">
                <span>{{
                  f.conflict ? '需求超出预算' : '需求在预算内'
                }}</span>{{ f.demand }} W <ArrowRight /> {{ f.load }} W
              </div>
            </section>
            <section class="panel room" v-for="(r, i) in f.rooms" :key="r.id">
              <div class="between">
                <h2>
                  <component :is="i ? BedDouble : Sofa" />{{ r.name
                  }}<small>{{
                    r.occupied === null ? '未知' : r.occupied ? '有人' : '无人'
                  }}</small>
                </h2>
                <button class="link" @click="open(i)">
                  <SlidersHorizontal />{{
                    r.manual ? '接管中 ' + r.remaining + ' 分钟' : '手动控制'
                  }}
                </button>
              </div>
              <div class="sensors">
                <span><Thermometer />{{ r.temp ?? '—' }} °C</span
                ><span><Droplets />{{ r.humidity ?? '—' }} %</span
                ><span><Sun />{{ r.lux ?? '—' }} lx</span>
              </div>
              <div class="devices">
                <span :class="{ on: r.level }"
                  ><Lightbulb />{{ r.level ? r.level + ' 档' : '关闭' }}</span
                ><span :class="{ on: r.fan }"
                  ><Fan :class="{ spin: r.fan && running }" />{{
                    r.fan ? '开启' : '关闭'
                  }}</span
                ><small :class="{ notice: r.fault || r.want !== r.power }">{{
                  r.reason
                }}</small>
              </div>
            </section>
          </div>
        </div>
        <div v-if="suggestion" class="advice">
          <Lightbulb />{{ suggestion
          }}<button class="link" @click="navigate(2)">查看事件</button>
        </div>
        <div class="lower">
          <section class="panel graph">
            <div class="between">
              <h2><Activity />功率轨迹</h2>
              <div class="legend"><span>执行</span><span>需求</span></div>
            </div>
            <svg viewBox="0 0 620 108" preserveAspectRatio="none">
              <path
                d="M0 19H600M0 59H600M0 100H600"
                stroke="#2d4154"
                stroke-dasharray="4 4"
              />
              <path
                :d="'M0 ' + (100 - setup.limit * 2.7) + 'h600'"
                stroke="#eabc73"
                stroke-dasharray="6 6"
              />
              <polyline
                :points="path('demand')"
                stroke="#87abff"
                fill="none"
                stroke-width="2.5"
              />
              <polyline
                :points="path('load')"
                stroke="#59e7be"
                fill="none"
                stroke-width="3"
              />
              <circle
                :cx="history.length > 1 ? 600 : 3"
                :cy="100 - f.load * 2.7"
                r="4"
                fill="#59e7be"
              />
            </svg>
            <div class="between">
              <small>第 {{ history[0].t }} 分钟</small
              ><small>虚线为预算 · {{ setup.limit }} W</small
              ><small>第 {{ f.t }} 分钟</small>
            </div>
          </section>
          <section class="panel summary">
            <div class="between">
              <h2><ChartNoAxesCombined />本轮指标</h2>
              <button class="link" @click="navigate(1)">
                对比策略 <ArrowRight />
              </button>
            </div>
            <div class="numbers">
              <div>
                <small>累计能耗</small>{{ stats.energy_wh.toFixed(2) }} Wh
              </div>
              <div><small>功率冲突</small>{{ stats.conflicts }} 次</div>
              <div>
                <small>体感越界率</small>{{ pct(stats.comfort_violation_rate) }}
              </div>
              <div>
                <small>照度不足率</small>{{ pct(stats.light_deficit_rate) }}
              </div>
            </div>
          </section>
        </div>
      </template>
      <section v-if="tab === 1" class="panel details">
        <h2>{{ scene.title }} · 完整 {{ scene.duration }} 分钟</h2>
        <p>
          相同扰动、预算 {{ setup.limit }} W
          和偏好，独立重跑各策略。对比不包含临时手动操作。
        </p>
        <div v-if="busy">正在计算…</div>
        <template v-else>
          <div class="bars" v-for="r in results" :key="r.name">
            <span>{{ r.name }}</span>
            <div class="track">
              <i
                :style="{
                  width:
                    (r.energy_wh /
                      Math.max(1, ...results.map((m) => m.energy_wh))) *
                      100 +
                    '%',
                }"
              />
            </div>
            {{ r.energy_wh.toFixed(2) }} Wh
          </div>
          <div class="scroll">
            <table>
              <thead>
                <tr>
                  <th>控制策略</th>
                  <th>峰值</th>
                  <th>体感越界率</th>
                  <th>照度不足率</th>
                  <th>设备切换</th>
                  <th>需求冲突</th>
                  <th>降载动作</th>
                  <th>安全拒绝</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="r in results" :key="r.name">
                  <td>{{ r.name }}</td>
                  <td>{{ r.peak }} W</td>
                  <td>{{ pct(r.comfort_violation_rate) }}</td>
                  <td>{{ pct(r.light_deficit_rate) }}</td>
                  <td>{{ r.device_switches }}</td>
                  <td>{{ r.conflicts }}</td>
                  <td>{{ r.adjusted }}</td>
                  <td>{{ r.rejected }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p>
            体感按开风扇时降低 2 °C
            估算。两项比率按有人房间分钟计算。节能结论需要结合舒适度和多种子实验判断。
          </p>
        </template>
      </section>
      <section v-if="tab === 1" class="panel details benchmark">
        <h2><ChartNoAxesCombined />冻结测试集 · 历史实验快照</h2>
        <p>
          以下数值固定于版本
          {{
            benchmark.metadata.commit.slice(0, 7)
          }}，不随上方控件变化。每种策略按
          {{ benchmark.scenarios.length }} 个测试场景、{{
            benchmark.metadata.environment_seeds.length
          }}
          个环境种子等权平均。学习算法分别独立训练 5 次，每次 96 轮。±
          表示训练种子间的样本标准差。
        </p>
        <div class="scroll">
          <table>
            <thead>
              <tr>
                <th>控制策略</th>
                <th>样本</th>
                <th>能耗</th>
                <th>体感越界率</th>
                <th>照度不足率</th>
                <th>平均切换次数</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in benchmark.results" :key="r.mode">
                <td>{{ labels[r.mode] }}</td>
                <td>{{ r.n }}</td>
                <td>
                  {{ r.energy_wh.mean.toFixed(2)
                  }}{{
                    r.energy_wh.sd === null
                      ? ''
                      : ' ± ' + r.energy_wh.sd.toFixed(2)
                  }}
                  Wh
                </td>
                <td>
                  {{ pct(r.comfort_violation_rate.mean)
                  }}{{
                    r.comfort_violation_rate.sd === null
                      ? ''
                      : ' ± ' + pct(r.comfort_violation_rate.sd)
                  }}
                </td>
                <td>
                  {{ pct(r.light_deficit_rate.mean)
                  }}{{
                    r.light_deficit_rate.sd === null
                      ? ''
                      : ' ± ' + pct(r.light_deficit_rate.sd)
                  }}
                </td>
                <td>{{ r.device_switches.mean.toFixed(1) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p>
          这批仿真中，QMIX
          比独立规则更少出现体感越界，同时耗电更多、照度不足更频繁。暂不能据此宣称节能。局部神经网络移除了全局混合与团队奖励。去掉切换惩罚后，平均切换次数从
          3.97 增至 7.53。
        </p>
      </section>
      <section v-if="tab === 2" class="panel details">
        <h2>最近 100 条事件</h2>
        <div class="event" v-for="e in events" :key="e.event_id">
          <small>{{ new Date(e.timestamp).toLocaleString() }}</small><span>{{
            (e.source === 'device' ? '设备 · ' : '仿真 · ') + e.type
          }}</span
          >{{ e.message }}
        </div>
      </section>
      <footer>
        栖衡　/　多智能体智能家居实验平台　 ·　{{
          tab === 3
            ? '指令由 MQTT 网关下发'
            : tab === 2
              ? '按事件来源区分仿真与设备'
              : '数据由本地仿真器生成'
        }}
      </footer>
    </template>
    <p v-else-if="!error">正在加载仿真环境…</p>
  </main>
  <dialog ref="dialog">
    <div class="between">
      <h2>
        {{
          selected === 2 ? '仿真偏好' : f?.rooms[selected]?.name + '手动接管'
        }}
      </h2>
      <button class="icon" @click="dialog?.close()"><X /></button>
    </div>
    <p class="notice" v-if="error">{{ error }}</p>
    <form v-if="selected === 2" @submit.prevent="save">
      <label
        >随机种子<input
          type="number"
          min="0"
          max="99999"
          v-model.number="seed"
          required
      /></label>
      <label
        >覆盖场景预设照度<input type="checkbox" v-model="draft.enabled"
      /></label>
      <label
        >客厅目标 lx<input
          :disabled="!draft.enabled"
          type="number"
          min="100"
          max="400"
          v-model.number="draft.living_room"
          required
      /></label>
      <label
        >卧室目标 lx<input
          :disabled="!draft.enabled"
          type="number"
          min="100"
          max="400"
          v-model.number="draft.bedroom"
          required
      /></label>
      <label
        >通风偏好<select v-model="draft.fan_mode">
          <option value="auto">策略决定</option>
          <option value="occupied">有人时开启</option>
          <option value="off">保持关闭</option>
        </select></label
      >
      <label
        >仿真静音开始（第几分钟）<input
          required
          type="number"
          min="0"
          max="1439"
          v-model.number="draft.quiet_start"
      /></label>
      <label
        >仿真静音结束（第几分钟）<input
          required
          type="number"
          min="0"
          max="1440"
          v-model.number="draft.quiet_end"
      /></label>
      <small
        >起止相同表示不额外静音。接管操作不会改写偏好。照度与通风偏好也适用于实物单轮推理。</small
      >
      <button class="primary">保存并重新运行</button>
    </form>
    <form v-else @submit.prevent="step(1, form)">
      <label
        >灯光档位<select v-model="form.level">
          <option v-for="v in [0, 1, 2, 3]" :value="v" :key="v">
            {{ v ? v + ' 档' : '关闭' }}
          </option>
        </select></label
      >
      <label>风扇<input type="checkbox" v-model="form.fan" /></label>
      <label
        >接管时长<select v-model="form.minutes">
          <option v-for="v in [5, 15, 30, 60]" :key="v" :value="v">
            {{ v }} 分钟
          </option>
        </select></label
      >
      <small>应用后推进 1 分钟，保持暂停。超时自动恢复策略。</small>
      <button class="primary" :disabled="done || busy">
        {{ done ? '本轮结束，请重播' : '应用手动设置' }}
      </button>
      <button
        type="button"
        v-if="f?.rooms[selected]?.manual"
        :disabled="done || busy"
        @click="step(1, { ...form, minutes: 0 })"
      >
        解除接管
      </button>
    </form>
  </dialog>
</template>
