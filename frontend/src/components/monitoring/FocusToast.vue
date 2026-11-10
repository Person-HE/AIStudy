<!-- FocusToast（T-085 rule 2，L1 提示右上浮签）：文案=focus 响应 reason（后端常量组），
     3s 自动消失、右上×可关；组件不得自造文案、不含 intervention_id（none/hint 不建 log）。
     走时台化：surface 小牌 + 类型左缘黄铜刻条，与 toast 堆叠同侧（顶右）。 -->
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
  <div :data-remaining="remaining" v-if="visible" class="focus-toast k-card" role="status">
    <span class="toast-text">{{ props.text }}</span>
    <button class="toast-close" type="button" aria-label="关闭提醒" @click="close">×</button>
  </div>
</template>

<style scoped>
.focus-toast {
  position: fixed;
  top: var(--space-4);
  right: var(--space-4);
  z-index: 60;
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-3);
  border-left: 3px solid var(--c-primary); /* 类型左缘刻条：拉回提示=黄铜 */
  font-size: var(--text-xs);
  color: var(--c-ink);
}

.toast-text {
  max-width: 260px;
}

.toast-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: var(--space-6);
  height: var(--space-6);
  border: none;
  background: none;
  color: var(--c-mark);
  cursor: pointer;
  font-size: var(--text-md);
  line-height: 1;
  padding: 0;
  transition: color var(--dur-1) var(--ease-soft);
}

.toast-close:hover {
  color: var(--c-ink);
}
</style>
