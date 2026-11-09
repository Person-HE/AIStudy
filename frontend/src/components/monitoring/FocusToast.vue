<!-- FocusToast（T-085 rule 2，L1 小提示右下角）：文案=focus 响应 reason（后端常量组），
     3s 自动消失、右上×可关；组件不得自造文案、不含 intervention_id（none/hint 不建 log）。 -->
<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";

const props = defineProps<{ text: string }>();
const emit = defineEmits<{ close: [] }>();

const visible = ref(true);
let timer: ReturnType<typeof setTimeout> | null = null;
const remaining = computed(() => Math.max(0, Math.ceil((deadlineAt.value - Date.now()) / 1000)));
const deadlineAt = ref(0);

function close() {
  visible.value = false;
  emit("close");
}

onMounted(() => {
  deadlineAt.value = Date.now() + 3000;
  timer = setTimeout(close, 3000); // 3s 自动消失（不打断）
});
onUnmounted(() => {
  if (timer !== null) clearTimeout(timer);
});
</script>

<template>
  <div v-if="visible" class="focus-toast" role="status" :data-remaining="remaining">
    <span class="toast-text">{{ props.text }}</span>
    <button class="toast-close" type="button" aria-label="关闭提醒" @click="close">×</button>
  </div>
</template>

<style scoped>
.focus-toast {
  position: fixed;
  right: 16px;
  bottom: 16px;
  z-index: 60;
  display: flex;
  align-items: center;
  gap: 8px;
  background: var(--surface-paper);
  color: var(--text-primary);
  border: 1px solid var(--accent-strong);
  border-radius: var(--radius-worn);
  padding: 10px 12px;
  box-shadow: var(--shadow-elev-2);
}
.toast-text {
  max-width: 260px;
}
.toast-close {
  border: none;
  background: none;
  color: var(--text-faint);
  cursor: pointer;
  font-size: 16px;
  line-height: 1;
}
</style>
