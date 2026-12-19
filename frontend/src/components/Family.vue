<script lang="ts">
export type Member = {
  id: string
  name: string
  lux_bias: number
  heat_bias: number
}
</script>
<script setup lang="ts">
import { ref } from 'vue'
import { Users, Plus, Trash2, X } from 'lucide-vue-next'
const props = defineProps<{ members: Member[]; busy: boolean; error: string }>()
const emit = defineEmits<{ save: [Member[]]; opened: [boolean] }>()
const dialog = ref<HTMLDialogElement>()
const draft = ref<Member[]>([])
function open() {
  draft.value = props.members.map((p) => ({ ...p }))
  dialog.value?.showModal()
  emit('opened', true)
}
function close() {
  dialog.value?.close()
}
function add() {
  draft.value.push({
    id: 'm_' + Date.now().toString(36),
    name: '',
    lux_bias: 0,
    heat_bias: 0,
  })
}
function remove(i: number) {
  if (!draft.value[i].name || confirm('保存后移除该成员及其调光历史，继续吗？'))
    draft.value.splice(i, 1)
}
defineExpose({ close })
</script>
<template>
  <button @click="open"><Users />家庭成员</button>
  <dialog ref="dialog" @close="emit('opened', false)">
    <div class="between">
      <h2>家庭成员</h2>
      <button aria-label="关闭成员设置" @click="close"><X /></button>
    </div>
    <p>
      用昵称区分家人。在房间中选择成员后，按个人偏好调整照度和通风阈值。负数表示调暗或提前通风。
    </p>
    <form @submit.prevent="emit('save', draft)">
      <div class="person" v-for="(p, i) in draft" :key="p.id">
        <div class="between">
          <input
            aria-label="昵称"
            placeholder="昵称"
            required
            maxlength="12"
            v-model.trim="p.name"
          /><button type="button" aria-label="删除成员" @click="remove(i)">
            <Trash2 />
          </button>
        </div>
        <label
          >照度调整（lx）<input
            type="number"
            min="-150"
            max="150"
            required
            v-model.number="p.lux_bias"
        /></label>
        <label
          >通风阈值调整（°C）<input
            type="number"
            min="-5"
            max="5"
            required
            v-model.number="p.heat_bias"
        /></label>
      </div>
      <small v-if="error">{{ error }}</small>
      <div class="between">
        <button type="button" :disabled="draft.length >= 8" @click="add">
          <Plus />添加成员</button
        ><button class="primary" :disabled="busy">保存成员</button>
      </div>
    </form>
  </dialog>
</template>
<style scoped>
.person {
  display: grid;
  gap: 9px;
  padding: 14px;
  background: #0d1c2a;
  border-radius: 12px;
}
input {
  width: 104px;
  padding: 6px 8px;
}
.person .between input {
  width: 65%;
}
small {
  color: #ffc775;
}
</style>
