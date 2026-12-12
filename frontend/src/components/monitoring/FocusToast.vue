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
    <span class="toast-seal" aria-hidden="true">执</span>
    <span class="toast-text">{{ props.text }}</span>
    <button class="toast-close" type="button" aria-label="关闭提醒" @click="close">×</button>
  </div>
</template>

<style scoped>
/* 执事介入提示条：.steward 语言缩略版（蜡封小章 + 宋体台词 + mono 关闭钮），右上堆叠同 toast 位 */
.focus-toast {
  position: fixed;
  top: var(--s4);
  right: var(--s4);
  z-index: 60;
  display: flex;
  align-items: center;
  gap: var(--s3);
  padding: var(--s2) var(--s3);
  border-left: 3px solid var(--seal);
  font-size: var(--fs-small);
  color: var(--ink);
}

/* 蜡封小章：执事印（斜置 -8°，章面同族） */
.toast-seal {
  flex: none;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--seal);
  color: var(--surface);
  font: 900 12px / 1 var(--display);
  transform: rotate(-8deg);
  box-shadow: 0 1px 0 rgba(34, 26, 14, 0.25);
}

/* 宋体台词 */
.toast-text {
  max-width: 260px;
  font-family: var(--body);
  line-height: 1.6;
}

/* mono 关闭钮 */
.toast-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: var(--s5);
  height: var(--s5);
  border: none;
  background: none;
  color: var(--muted);
  cursor: pointer;
  font-family: var(--mono);
  font-size: var(--fs-body);
  line-height: 1;
  padding: 0;
  transition: color var(--t-fast) var(--ease-soft);
}

.toast-close:hover {
  color: var(--ink);
}
</style>
