<script setup lang="ts">
// DecomposePlaceholder（T-028 规则 2/3；frontend §3.3）：
// pending/running → 轮系骨架（skeleton 刻线三横条）+「AI 拆解中…」；
// failed → EmptyState+「重试」CTA（重拆走父级 refine）。
// 走时台化：占位=停转轮系位（刻线条静场，无匀速闪烁——COMP-04 同款约束）。
import EmptyState from "../common/EmptyState.vue";
import type { DecomposeState } from "../../services/plans";

defineProps<{ decompose: DecomposeState }>();
const emit = defineEmits<{ (e: "retry"): void }>();
</script>

<template>
  <div v-if="decompose.status === 'pending' || decompose.status === 'running'" class="skeleton" aria-busy="true">
    <div class="bar w70"></div>
    <div class="bar w50"></div>
    <div class="bar w60"></div>
    <p class="hint">AI 拆解中…</p>
  </div>
  <div v-else-if="decompose.status === 'failed'" class="failed">
    <EmptyState title="计划生成失败，可点重试">
      <button class="btn retry" type="button" @click="emit('retry')">重试</button>
    </EmptyState>
  </div>
</template>

<style scoped>
.skeleton {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding: var(--space-2) 0;
}

.bar {
  height: 14px;
  border-radius: var(--radius-plate);
  background: repeating-linear-gradient(45deg, var(--c-surface), var(--c-surface) 8px, var(--c-plate) 8px, var(--c-plate) 16px);
  border: 1px solid var(--c-hairline);
}

.w70 { width: 70%; }
.w50 { width: 50%; }
.w60 { width: 60%; }

.hint {
  color: var(--c-ink-2);
  font-size: var(--text-xs);
  margin: var(--space-1) 0 0;
}
</style>
