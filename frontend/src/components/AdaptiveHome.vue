<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import {
  Plus,
  Pause,
  Play,
  Lightbulb,
  Fan,
  SlidersHorizontal,
  Sun,
  Thermometer,
  Users,
  Waypoints,
  Download,
  X,
  Clock3,
  Trash2,
  ChevronRight,
} from 'lucide-vue-next'
import HomeLab from './HomeLab.vue'
import RoomDrawing from './RoomDrawing.vue'
import Family, { type Member } from './Family.vue'
import { House, DoorOpen, BookOpen, Film, Moon, LogOut } from 'lucide-vue-next'
const scenes = [
  ['日常', House, '沿用各房间的占用和设备设置'],
  ['回家', DoorOpen, '客厅有人，自动补光与通风'],
  ['阅读', BookOpen, '书房优先，照度基准至少 450 lx'],
  ['观影', Film, '客厅照度基准降至 60 lx'],
  ['睡眠', Moon, '卧室保留通风，自动照明关闭'],
  ['离家', LogOut, '关闭所有自动控制的设备'],
] as const
const policies: Record<string, string> = {
  fair: '公平协同',
  rule: '共享规则',
  vdn: '共享价值网络',
  temporal: '长期回报策略',
}
const family = ref<InstanceType<typeof Family>>()
const labOpen = ref(false)
const editingMembers = ref(false)
type Action = { level: number; fan: boolean }
type Room = {
  id: string
  name: string
  kind: string
  area: number
  target: number
  threshold: number
  priority: number
  light_w: number
  fan_w: number
  occupied: boolean
  ambient: number
  temp: number
  manual: Action | null
  node: string | null
  member: string | null
  previous: Action | null
}
type Home = {
  scene: string
  members: Member[]
  budget: number
  rooms: Room[]
  policy: string
  minute: number
  daylight: boolean
}
type Result = {
  service: number | null
  explanation: string
  occupied: boolean
  target: number
  threshold: number
  priority: number
  id: string
  reason: string
  requested: Action
  action: Action
  lux: number
  watts: number
  demand: number
}
type Plan = {
  comparison: { policy: string; load: number; changed: string[] }
  home: Home
  results: Result[]
  measured: Record<string, number | null>
  load: number
  demand: number
}
type Catalog = {
  hardware: boolean
  templates: Record<string, Home>
  profiles: Record<string, Room>
}
const emit = defineEmits<{ mirror: [boolean] }>()
const catalog = ref<Catalog>(),
  home = ref<Home>(),
  plan = ref<Plan>(),
  selected = ref(''),
  busy = ref(false),
  playing = ref(true),
  error = ref(''),
  notice = ref('')
const current = computed(() =>
  home.value?.rooms.find((r) => r.id === selected.value),
)
const result = computed(() =>
  plan.value?.results.find((r) => r.id === selected.value),
)
const fixed = computed(() => home.value?.rooms.some((r) => r.node))
const count = computed(() => home.value?.rooms.length || 0)
const time = computed(() => {
  const n = home.value?.minute || 0
  return [Math.floor(n / 60), n % 60]
    .map((v) => String(v).padStart(2, '0'))
    .join(':')
})
const editor = ref<HTMLDialogElement>(),
  draft = ref<Room>(),
  adding = ref(false),
  choose = ref<HTMLDialogElement>(),
  panel = ref<HTMLElement>()
const key = 'qiheng-v2',
  history = ref<Record<string, number[]>>({})
const sampleKey = computed(() =>
  current.value?.member
    ? selected.value + ':' + current.value.member
    : selected.value,
)
const samples = computed(() => history.value[sampleKey.value] || [])
const person = computed(() =>
  home.value?.members.find((m) => m.id === current.value?.member),
)
const adjusted = computed(() =>
  Math.max(
    -150,
    Math.min(150, suggestion.value - (current.value?.target || 0)),
  ),
)
const suggestion = computed(() =>
  Math.max(
    30,
    Math.min(
      600,
      Math.round(
        samples.value.reduce((a, b) => a + b, 0) / samples.value.length,
      ),
    ),
  ),
)
let timer: number
let disposed = false
const meter = ref({ minutes: 0, active: 0, other: 0 })
function resetMeter() {
  meter.value = { minutes: 0, active: 0, other: 0 }
}
const copy = <T,>(x: T): T => JSON.parse(JSON.stringify(x))
function persist() {
  try {
    const snapshot = copy(home.value!)
    for (const r of snapshot.rooms)
      if (r.node) {
        r.ambient = 0
        r.temp = 25
        r.occupied = false
      }
    localStorage.setItem(
      key,
      JSON.stringify({ home: snapshot, history: history.value }),
    )
  } catch {
    notice.value = '本机存储不可用，刷新后配置可能丢失'
  }
}
async function run(next: Home, step = false) {
  if (busy.value) return false
  busy.value = true
  error.value = ''
  try {
    const res = await fetch('/api/v2/plan?step=' + step, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(next),
    })
    const data = await res.json()
    if (disposed) return false
    if (!res.ok)
      throw Error(
        typeof data.detail === 'string'
          ? data.detail
          : '请检查数值范围、房间名称或实物映射是否重复',
      )
    const p: Plan = data
    if (
      p.home.policy !== home.value?.policy ||
      p.home.rooms.some((r) => r.node)
    )
      resetMeter()
    else if (step) {
      meter.value.minutes++
      meter.value.active += p.load / 60
      meter.value.other += p.comparison.load / 60
    }
    plan.value = p
    home.value = p.home
    if (!current.value) selected.value = p.home.rooms[0].id
    emit('mirror', !!fixed.value)
    if (!step || p.home.minute % 10 === 0) persist()
    return true
  } catch (e) {
    playing.value = false
    error.value = e instanceof Error ? e.message : '调度失败'
    return false
  } finally {
    busy.value = false
  }
}
async function init() {
  try {
    const res = await fetch('/api/v2/homes')
    if (!res.ok) throw Error('无法加载户型')
    const cat: Catalog = await res.json()
    catalog.value = cat
    let saved
    try {
      saved = JSON.parse(localStorage.getItem(key) || 'null')
    } catch {
      notice.value = '未能读取上次的户型'
    }
    if (saved?.home?.rooms?.length) {
      history.value = saved.history || {}
      if (await run(saved.home)) return
      notice.value = '上次配置无法恢复，已暂停。可选择模板重新开始'
    } else await run(cat.templates['6'])
  } catch {
    error.value = '无法连接本地服务，请检查演示程序后重试'
  }
}
onMounted(() => {
  init()
  timer = window.setInterval(() => {
    if (
      playing.value &&
      home.value &&
      !document.hidden &&
      !busy.value &&
      !editingMembers.value &&
      !labOpen.value &&
      !editor.value?.open &&
      !choose.value?.open
    )
      run(home.value, true)
  }, 2000)
})
onUnmounted(() => {
  disposed = true
  clearInterval(timer)
})
async function reset(size: string) {
  if (
    await run({
      ...catalog.value!.templates[size],
      members: home.value?.members || [],
    })
  ) {
    resetMeter()
    history.value = {}
    selected.value = home.value!.rooms[0].id
    persist()
    choose.value?.close()
    playing.value = true
    notice.value = ''
  }
}
function nextMinute() {
  playing.value = false
  if (home.value) run(home.value, true)
}
async function saveMembers(members: Member[]) {
  const h = home.value!
  const ids = new Set(members.map((m) => m.id))
  const rooms = h.rooms.map((r) =>
    r.member && !ids.has(r.member) ? { ...r, member: null } : r,
  )
  if (await run({ ...h, rooms, members })) {
    for (const k in history.value)
      if (k.includes(':') && !ids.has(k.split(':')[1])) delete history.value[k]
    persist()
    family.value?.close()
  }
}
function assign(id: string) {
  const h = home.value!
  const rooms = h.rooms.map((r) =>
    r.id === selected.value
      ? { ...r, member: id || null, occupied: id ? true : r.occupied }
      : id && r.member === id
        ? { ...r, member: null }
        : r,
  )
  change({ rooms })
}
function accept() {
  if (!person.value) {
    update({ target: suggestion.value, manual: null })
    return
  }
  const h = home.value!
  change({
    members: h.members.map((p) =>
      p.id === person.value!.id ? { ...p, lux_bias: adjusted.value } : p,
    ),
    rooms: h.rooms.map((r) =>
      r.id === selected.value ? { ...r, manual: null } : r,
    ),
  })
}
function change(part: Partial<Home>) {
  if (home.value) run({ ...home.value, ...part })
}
function update(part: Partial<Room>) {
  change({
    rooms: home.value!.rooms.map((r) =>
      r.id === selected.value ? { ...r, ...part } : r,
    ),
  })
}
function pick(id: string) {
  selected.value = id
  if (window.innerWidth < 900)
    panel.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
function profile(kind: string) {
  const old = draft.value!
  draft.value = {
    ...catalog.value!.profiles[kind],
    id: old.id,
    name: adding.value ? kind : old.name,
  }
  if (adding.value) {
    let suffix = 2
    while (home.value!.rooms.some((r) => r.name === draft.value!.name))
      draft.value.name = kind + suffix++
  }
}
function edit(add = false) {
  adding.value = add
  draft.value = copy(current.value!)
  if (add) {
    draft.value.id = 'r_' + Date.now()
    profile('书房')
  }
  editor.value?.showModal()
}
async function save() {
  const d = copy(draft.value!)
  if (d.node) {
    d.manual = null
    d.member = null
  }
  if (d.manual) {
    if (!d.light_w) d.manual.level = 0
    if (!d.fan_w) d.manual.fan = false
  }
  const rooms = adding.value
    ? [...home.value!.rooms, d]
    : home.value!.rooms.map((r) => (r.id === d.id ? d : r))
  const old = current.value!
  if (await run({ ...home.value!, rooms })) {
    selected.value = d.id
    if (
      !adding.value &&
      (old.kind !== d.kind ||
        old.area !== d.area ||
        old.light_w !== d.light_w ||
        d.node)
    )
      clearRoom(d.id)
    if (
      d.manual &&
      d.light_w &&
      !d.node &&
      (adding.value || !old.manual || old.manual.level !== d.manual.level)
    ) {
      history.value[sampleKey.value] = [
        ...samples.value,
        result.value!.lux,
      ].slice(-10)
      persist()
    }
    editor.value?.close()
  }
}
function clearSamples() {
  delete history.value[sampleKey.value]
  persist()
}
function clearRoom(id: string) {
  for (const k in history.value)
    if (k === id || k.startsWith(id + ':')) delete history.value[k]
  persist()
}
async function remove() {
  const id = selected.value
  if (
    confirm('确认移除该房间及其调光历史？') &&
    (await run({
      ...home.value!,
      rooms: home.value!.rooms.filter((r) => r.id !== id),
    }))
  ) {
    clearRoom(id)
    editor.value?.close()
  }
}
function download() {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(
    new Blob(
      [
        JSON.stringify(
          {
            version: '2.1',
            simulationTotals: meter.value,
            mode: fixed.value ? 'hybrid-preview' : 'simulation',
            ...plan.value,
          },
          null,
          2,
        ),
      ],
      { type: 'application/json' },
    ),
  )
  a.download = '栖衡-全屋调度.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
const number = (e: Event) => Number((e.target as HTMLInputElement).value)
</script>
<template>
  <main class="shell adaptive">
    <div v-if="error" class="error">
      {{ error }} · {{ plan ? '当前保留上次有效方案' : '尚无有效方案' }}
      <button @click="home ? run(home) : init()">重试</button>
      <button v-if="catalog" @click="choose?.showModal()">选择户型</button>
    </div>
    <p v-if="notice">{{ notice }}</p>
    <template v-if="home && plan && current && result">
      <div class="toolbar">
        <div>
          <h1>全屋协同调度</h1>
          <small
            >{{ count }} 个区域　/　{{
              plan.results.filter((r) => r.occupied).length
            }}
            区有人　/　{{
              fixed ? '实物只读 · 不下发命令' : '本地自动决策 · 模拟时钟'
            }}</small
          >
        </div>
        <div class="row tools">
          <select
            aria-label="全屋策略"
            :value="home.policy"
            :disabled="busy"
            @change="
              change({ policy: ($event.target as HTMLSelectElement).value })
            "
          >
            <option value="fair">公平协同</option>
            <option value="rule">共享规则</option>
            <option value="temporal">长期回报策略</option>
            <option value="vdn">共享价值网络 · 实验</option>
          </select>
          <HomeLab
            :home="home"
            :disabled="busy || !!fixed"
            :policies="policies"
            @opened="labOpen = $event"
          />
          <Family
            ref="family"
            :members="home.members"
            :busy="busy"
            :error="error"
            @opened="editingMembers = $event"
            @save="saveMembers"
          />
          <button @click="choose?.showModal()"><Waypoints />切换户型</button>
          <button class="primary" :disabled="count >= 12" @click="edit(true)">
            <Plus />新增房间
          </button>
        </div>
      </div>
      <div class="scene-strip">
        <button
          v-for="[label, icon] in scenes"
          :key="label"
          :aria-pressed="home.scene === label"
          :disabled="busy"
          @click="change({ scene: label })"
        >
          <component :is="icon" />{{ label }}
        </button>
        <small>{{ scenes.find((s) => s[0] === home!.scene)?.[2] }}</small>
      </div>
      <p v-if="home.scene !== '日常'" class="scene-note">
        场景临时改变模拟占用，返回日常即可还原。{{
          home.rooms.some((r) => r.manual || r.node)
            ? '手动与实物设备维持原状态。'
            : ''
        }}目标房间缺失时使用首个自动区域。
      </p>
      <div class="layout">
        <section class="panel floor">
          <div class="between">
            <h2>
              <Clock3 />{{ time }}
              <small>{{ playing ? '每 2 秒推进 1 分钟' : '已暂停' }}</small>
            </h2>
            <div class="row">
              <button @click="playing = !playing">
                <Pause v-if="playing" /><Play v-else />{{
                  playing ? '暂停' : '继续'
                }}
              </button>
              <button :disabled="busy" @click="nextMinute">单步</button>
            </div>
          </div>
          <div
            class="blueprint"
            :class="{ two: count <= 4, single: count === 1, many: count > 9 }"
          >
            <button
              class="zone"
              v-for="(r, i) in home.rooms"
              :key="r.id"
              :aria-pressed="r.id === selected"
              :class="{
                chosen: r.id === selected,
                lit: plan.results[i].action.level > 0,
              }"
              @click="pick(r.id)"
            >
              <RoomDrawing class="drawing" :kind="r.kind" />
              <span class="between"
                ><b>{{ r.name }}</b
                ><Users v-if="plan.results[i].occupied"
              /></span>
              <span class="reading"
                >{{ r.temp.toFixed(1) }}° ·
                {{ Math.round(plan.results[i].lux) }} lx</span
              >
              <span
                class="reason"
                :class="{ amber: plan.results[i].demand > plan.results[i].watts }"
                >{{ plan.results[i].reason }}</span
              >
              <span class="between power"
                ><span class="row"
                  ><Lightbulb
                    v-if="r.light_w"
                    :class="{ gold: plan.results[i].action.level }" /><Fan
                    v-if="r.fan_w"
                    :class="{ wind: plan.results[i].action.fan }" /></span
                >{{ plan.results[i].watts }} W</span
              >
            </button>
          </div>
          <div class="between dim">
            <label v-if="home.daylight"
              >时刻<input
                aria-label="模拟时刻"
                type="range"
                min="0"
                max="1439"
                :value="home.minute"
                @change="change({ minute: number($event) })"
            /></label>
            <span v-else>选择区域可调节环境与设备</span>
            <label
              ><input
                type="checkbox"
                :checked="home.daylight"
                @change="change({ daylight: !home.daylight })"
              />模拟日照变化</label
            >
          </div>
        </section>
        <section ref="panel" class="panel editor">
          <div class="between">
            <h2>{{ current.name }}</h2>
            <button @click="edit()"><SlidersHorizontal />配置与接管</button>
          </div>
          <p>
            {{ current.kind }} · {{ current.area }} ㎡ · 优先级
            {{ result.priority }} ·
            {{ current.node ? '实物镜像' : '仿真节点' }}
          </p>
          <div class="measure">
            <span><Thermometer />{{ current.temp.toFixed(1) }} °C</span
            ><span><Sun />{{ Math.round(result.lux) }} lx</span
            ><span>{{ result.watts }} W</span>
          </div>
          <template v-if="current.node"
            ><p>
              实测功率
              {{ plan.measured[current.id] ?? '未提供' }}
              W，预算按配置功率估算。设备操作请到实物联调页。
            </p></template
          >
          <template v-else>
            <label class="between"
              >房间偏好<select
                aria-label="房间偏好"
                :value="current.member || ''"
                :disabled="busy"
                @change="assign(($event.target as HTMLSelectElement).value)"
              >
                <option value="">默认设置</option>
                <option v-for="m in home.members" :key="m.id" :value="m.id">
                  {{ m.name }}
                </option>
              </select></label
            >
            <small v-if="person"
              >照度调整 {{ person.lux_bias }} lx · 阈值调整
              {{ person.heat_bias }} °C（有人且自动时生效）</small
            >
            <label class="between"
              ><span>有人活动</span
              ><input
                type="checkbox"
                :checked="result.occupied"
                :disabled="home.scene !== '日常' || busy"
                @change="update({ occupied: !current.occupied })"
            /></label>
            <label class="between"
              >环境温度
              <input
                type="range"
                min="10"
                max="40"
                :value="current.temp"
                @change="update({ temp: number($event) })"
              />{{ current.temp }}°</label
            >
            <label class="between"
              >自然光
              <input
                type="range"
                min="0"
                max="600"
                step="5"
                :value="current.ambient"
                :disabled="home.daylight"
                @change="update({ ambient: number($event) })"
              />{{ current.ambient }} lx</label
            >
          </template>
          <div class="outcome">
            <div class="between">
              <strong>{{ result.reason }}</strong><span
                >{{ result.demand }} → {{ result.watts }} W</span
              >
            </div>
            <p>
              {{
                home.scene === '睡眠' && !current.node && !current.manual
                  ? '自动照明关闭'
                  : '目标 ' + result.target + ' lx'
              }}
              · 通风阈值 {{ result.threshold }}°C
            </p>
            <p class="explain">{{ result.explanation }}
            <strong v-if="home.policy === 'fair' && result.service != null">
              本区满足率 {{ (result.service * 100).toFixed(1) }}%
            </strong></p>
            <div v-if="current.light_w" class="between">
              <span><Lightbulb />照明</span>申请 {{ result.requested.level }} 档
              → {{ result.action.level }} 档
            </div>
            <div v-if="current.fan_w" class="between">
              <span><Fan />通风</span>申请{{
                result.requested.fan ? '开启' : '关闭'
              }}
              → {{ result.action.fan ? '开启' : '关闭' }}
            </div>
            <button v-if="current.manual" @click="update({ manual: null })">
              解除接管
            </button>
          </div>
          <template v-if="samples.length"
            ><p>
              {{ person?.name || '默认设置' }} · 最近
              {{ samples.length }} 次手动调光记录{{
                samples.length >= 3
                  ? person
                    ? '，建议个人照度调整 ' + adjusted + ' lx（所有房间）'
                    : '，建议目标 ' + suggestion + ' lx'
                  : '，满 3 次生成建议'
              }}
            </p>
            <div class="row">
              <button v-if="samples.length >= 3" @click="accept">
                采纳并恢复自动</button
              ><button @click="clearSamples">清除记录</button>
            </div></template
          >
          <div class="compare">
            <h2>同一时刻对照</h2>
            <p>
              {{ policies[home.policy] }}
              {{ plan.load }} W　·　{{ policies[plan.comparison.policy] }}
              {{ plan.comparison.load }} W
            </p>
            <small v-if="plan.comparison.changed.length"
              >动作有差异的房间为{{
                home.rooms
                  .filter((r) => plan!.comparison.changed.includes(r.id))
                  .map((r) => r.name)
                  .join('、')
              }}。</small
            >
            <small v-else>两种策略在当前预算下的执行方案相同。</small>
            <div v-if="!fixed" class="totals">
              <div class="between">
                <small>累计 {{ meter.minutes }} 个模拟分钟</small
                ><button
                  class="link"
                  :disabled="!meter.minutes"
                  @click="resetMeter"
                >
                  清零
                </button>
              </div>
              <div
                v-for="(v, k) in { active: meter.active, other: meter.other }"
                :key="k"
                class="between"
              >
                <span>{{
                  policies[
                    k === 'active' ? home.policy : plan.comparison.policy
                  ]
                }}</span>
                <b>{{ v.toFixed(2) }} Wh</b>
              </div>
              <small
                >同一组输入。仅推进时计入，切换策略或重载页面后清零。</small
              >
            </div>
          </div>
        </section>
        <section class="panel energy">
          <div class="between">
            <h2>全屋功率分配</h2>
            <span :class="{ amber: plan.demand > home.budget }"
              >需求 {{ plan.demand }} W　分配 {{ plan.load }} W</span
            >
          </div>
          <div class="bar">
            <div
              v-for="(r, i) in plan.results"
              :key="r.id"
              :style="{
                width: (r.watts / home.budget) * 100 + '%',
                background: 'hsl(' + ((158 + i * 26) % 360) + ' 60% 65%)',
              }"
              :title="home.rooms[i].name + ' ' + r.watts + ' W'"
            />
          </div>
          <div class="between">
            <label
              >共享预算
              <input
                aria-label="共享预算"
                type="range"
                min="1"
                :max="Math.max(home.budget, count * 20)"
                :value="home.budget"
                @change="change({ budget: number($event) })"
              />
              <input
                aria-label="功率上限"
                type="number"
                min="1"
                max="600"
                :key="home.budget + '-' + error"
                :value="home.budget"
                @change="change({ budget: number($event) })"
              />W</label
            >
            <button @click="download"><Download />导出方案</button>
          </div>
          <p v-if="plan.demand > home.budget" class="amber">
            已按优先级和舒适度缺口调整
            {{ plan.results.filter((r) => r.demand > r.watts).length }}
            个区域，保留固定负载。
          </p>
        </section>
      </div>
      <footer>
        栖衡 2.1　/　{{
          home.policy === 'vdn' ? '单步价值分解模型' : policies[home.policy]
        }}
        · 功率为配置估算 · 户型保存在当前浏览器
      </footer>
    </template>
    <p v-else-if="!error">正在加载户型…</p>

    <dialog ref="choose">
      <div class="between">
        <h2>选择户型模板</h2>
        <button @click="choose?.close()" aria-label="关闭模板"><X /></button>
      </div>
      <p>选择模板将替换当前户型并清空调光记录。</p>
      <button
        class="between option"
        v-for="(t, n) in catalog?.templates"
        :key="n"
        :disabled="busy"
        @click="reset(String(n))"
      >
        {{ n }} 区 · {{ t.rooms.map((r) => r.name).join(' / ')
        }}<ChevronRight />
      </button>
    </dialog>
    <dialog ref="editor">
      <div class="between">
        <h2>{{ adding ? '新增房间' : '房间配置' }}</h2>
        <button @click="editor?.close()" aria-label="关闭配置"><X /></button>
      </div>
      <form v-if="draft" @submit.prevent="save">
        <label
          >房间用途<select
            :value="draft.kind"
            @change="profile(($event.target as HTMLSelectElement).value)"
          >
            <option v-for="(_, k) in catalog?.profiles" :key="k">
              {{ k }}
            </option>
          </select></label
        >
        <small>切换用途会加载默认参数并解除接管。</small>
        <label
          >名称<input v-model="draft.name" maxlength="16" required
        /></label>
        <label
          >面积（㎡）<input
            type="number"
            min="3"
            max="100"
            v-model.number="draft.area"
            required
        /></label>
        <label
          >目标照度（lx）<input
            type="number"
            min="30"
            max="600"
            v-model.number="draft.target"
            required
        /></label>
        <label
          >通风阈值（°C）<input
            type="number"
            min="16"
            max="35"
            v-model.number="draft.threshold"
            required
        /></label>
        <label
          >优先级（5 最高）<input
            type="number"
            min="1"
            max="5"
            v-model.number="draft.priority"
            required
        /></label>
        <label
          >灯每档功率（W）<input
            type="number"
            min="0"
            max="10"
            v-model.number="draft.light_w"
            required
        /></label>
        <label
          >风扇功率（W）<input
            type="number"
            min="0"
            max="20"
            v-model.number="draft.fan_w"
            required
        /></label>
        <small>功率设为 0 表示不安装该设备。</small>
        <label v-if="catalog?.hardware"
          >数据源<select v-model="draft.node">
            <option :value="null">本地仿真</option>
            <option value="living_room">客厅 · 只读</option>
            <option value="bedroom">卧室 · 只读</option>
          </select></label
        >
        <template v-if="!draft.node">
          <label
            >手动接管<input
              type="checkbox"
              :checked="!!draft.manual"
              @change="
                draft.manual = draft.manual ? null : { level: 0, fan: false }
              "
          /></label>
          <template v-if="draft.manual"
            ><label v-if="draft.light_w"
              >灯光档位<select v-model.number="draft.manual.level">
                <option v-for="i in [0, 1, 2, 3]" :key="i">{{ i }}</option>
              </select></label
            >
            <label v-if="draft.fan_w"
              >打开风扇<input
                type="checkbox"
                v-model="draft.manual.fan" /></label
          ></template>
        </template>
        <small v-if="error" class="amber">{{ error }}</small>
        <div class="between">
          <button
            v-if="!adding"
            type="button"
            :disabled="count <= 1 || busy"
            @click="remove"
          >
            <Trash2 />移除房间
          </button>
          <button class="primary" :disabled="busy">
            {{ adding ? '添加并调度' : '保存并调度' }}
          </button>
        </div>
      </form>
    </dialog>
  </main>
</template>
<style scoped>
.totals {
  border-top: 1px solid var(--border);
  margin-top: 14px;
  padding-top: 8px;
  font-size: 13px;
}
.totals .between {
  margin-bottom: 6px;
}
.totals .link {
  padding: 2px;
  font-size: 12px;
}
.totals b {
  color: var(--mint);
}
.scene-strip {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
  padding: 9px;
  background: #101e2c;
  border-radius: 14px;
  border: 1px solid var(--border);
  margin-bottom: 16px;
}
.scene-strip button {
  background: transparent;
  border: 1px solid transparent;
  color: #adc1d4;
  padding: 7px 15px;
}
.scene-strip button[aria-pressed='true'] {
  color: var(--mint);
  background: #163635;
  border-color: #2c655b;
}
.scene-strip small {
  margin-left: auto;
  padding: 0 9px;
}
.scene-note {
  margin-top: -6px;
}
.outcome .explain {
  line-height: 1.7;
  color: #c6d7e8;
  overflow-wrap: anywhere;
}
.editor select {
  max-width: 60%;
  padding: 6px 10px;
}
@media (max-width: 760px) {
  .scene-strip button {
    flex: 1 1 26%;
    padding: 5px 7px;
  }
  .scene-strip small {
    margin: 4px auto;
  }
}

.compare {
  border-top: 1px solid var(--border);
  padding-top: 20px;
  margin-top: 22px;
  overflow-wrap: anywhere;
}
.compare h2 {
  font-size: 15px;
}
.dim {
  flex-wrap: wrap;
}
.compare p {
  color: var(--mint);
  margin: 10px 0 5px;
}
@media (max-width: 680px) {
  .adaptive .drawing {
    width: 42%;
    right: 2%;
    top: 29%;
    opacity: 0.56;
  }
}
.tools,
.energy .between {
  flex-wrap: wrap;
}
.layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(340px, 30%);
  grid-template-rows: max-content auto;
  gap: 16px;
  align-items: start;
}
.floor {
  grid-column: 1;
}
.editor {
  grid-row: 1/3;
  grid-column: 2;
  align-self: stretch;
}
.blueprint {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
  margin: 20px 0 14px;
  background: #445c70;
  padding: 5px;
  border: 2px solid #668094;
  border-radius: 8px;
}
.blueprint.two {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.blueprint.single {
  grid-template-columns: 1fr;
}
.zone {
  display: flex;
  align-items: stretch;
  flex-direction: column;
  align-self: stretch;
  min-height: 155px;
  text-align: left;
  gap: 5px;
  position: relative;
  isolation: isolate;
  overflow: hidden;
  padding: 15px;
  background: #112235;
  border: 2px solid transparent;
  border-radius: 3px;
}
.zone:before {
  content: '';
  position: absolute;
  top: -1px;
  height: 3px;
  width: 32%;
  background: #5c8499;
  left: 34%;
}
.zone:after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 42%;
  height: 4px;
  width: 16%;
  background: #455e71;
}
.zone.lit {
  background: radial-gradient(ellipse at 74% 55%, #494337, #232d34 70%);
}
.zone:hover,
.zone.chosen {
  border-color: var(--mint);
  background-color: #1c3541;
}
.zone.chosen {
  box-shadow: inset 0 0 28px #2bc8991c;
}
.zone b,
.editor h2 {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 17px;
}
.zone .between:first-of-type svg,
.wind,
.outcome strong {
  color: var(--mint);
}
.drawing {
  position: absolute;
  right: 5%;
  top: 20%;
  width: 55%;
  height: 59%;
  z-index: -1;
  color: #86a3c253;
}
.lit .drawing {
  color: #e6cf9870;
}
.reading,
.dim,
.reason {
  color: #b1c6d9;
  font-size: 13px;
}
.reason {
  margin-bottom: 10px;
  color: #abc6ec;
}
.power {
  margin-top: auto;
  font-weight: 600;
}
.power .row {
  color: #788ca1;
}
.amber,
.gold {
  color: #ffc775;
}
.measure,
.measure span,
.outcome span {
  display: flex;
  align-items: center;
  gap: 5px;
}
.measure {
  justify-content: space-between;
  font-size: 16px;
  margin: 20px 0;
  color: var(--mint);
}
.editor label {
  margin: 16px 0;
  font-size: 14px;
}
.editor input[type='range'] {
  width: 42%;
  padding: 0;
}
.outcome {
  background: #0e1a28;
  padding: 16px;
  border: 1px solid #284052;
  border-radius: 12px;
  margin-top: 20px;
  font-size: 14px;
}
.outcome .between + .between,
.outcome button {
  margin-top: 12px;
}
.bar {
  display: flex;
  border-radius: 5px;
  background: #324357;
  overflow: hidden;
  height: 11px;
  gap: 0;
  margin: 15px 0;
}
.bar div {
  transition: width 0.25s;
}
.energy input[type='number'] {
  width: 80px;
  padding: 6px;
}
.energy input[type='range'] {
  width: min(25vw, 320px);
  padding: 0;
}
.energy label {
  white-space: nowrap;
}
.option {
  width: 100%;
  margin: 10px 0;
  white-space: normal;
  text-align: left;
}
form {
  gap: 10px;
}
form input,
form select {
  padding: 5px 10px;
}
@media (min-width: 1200px) {
  .many {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}
@media (max-width: 1060px) {
  .zone {
    padding: 10px;
  }
  .layout {
    gap: 10px;
  }
  .floor {
    padding: 12px;
  }
}
@media (max-width: 900px) {
  .layout {
    display: flex;
    flex-direction: column;
  }
  .layout section {
    width: 100%;
  }
  .editor {
    order: 3;
  }
}
@media (max-width: 680px) {
  .blueprint {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .zone {
    min-height: 138px;
  }
  .floor h2 small {
    display: none;
  }
  .tools {
    flex-wrap: wrap;
  }
  .tools select,
  .tools button,
  .floor button:not(.zone) {
    padding: 7px;
    font-size: 13px;
  }
  .energy {
    padding: 14px;
  }
  .energy .between {
    gap: 10px;
  }
  .dim {
    font-size: 12px;
  }
  .measure {
    font-size: 14px;
  }
  .editor {
    padding: 16px;
  }
  .reading {
    font-size: 12px;
  }
}
</style>
