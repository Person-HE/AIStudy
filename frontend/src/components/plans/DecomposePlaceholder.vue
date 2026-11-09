<script setup lang="ts">
// DecomposePlaceholder（T-028 规则 2/3；frontend §3.3）：
// pending/running → 骨架屏+「AI 拆解中…」；failed → EmptyState+「重试」CTA（重拆走父级 refine）。
import EmptyState from "../common/EmptyState.vue";
import type { DecomposeState } from "../../services/plans";

defineProps<{ decompose: DecomposeState }>();
const emit = defineEmits<{ (e: "retry"): void }>();
</script>

<template>
  <div v-if="decompose.status === 'pending' || decompose.status === 'running'" class="skeleton">
    <div class="bar w70"></div>
    <div class="bar w50"></div>
    <div class="bar w60"></div>
    <p class="hint">AI 拆解中…</p>
  </div>
  <div v-else-if="decompose.status === 'failed'" class="failed">
    <EmptyState title="计划生成失败，可点重试">
      <button class="cta retry" type="button" @click="emit('retry')">重试</button>
    </EmptyState>
  </div>
</template>

<style scoped>
.skeleton {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 0;
}
.bar {
  height: 14px;
  border-radius: 4px;
  background: repeating-linear-gradient(45deg, var(--surface), var(--surface) 8px, var(--bg-base) 8px, var(--bg-base) 16px);
}
.w70 { width: 70%; }
.w50 { width: 50%; }
.w60 { width: 60%; }
.hint {
  color: var(--anneal);
  font-size: var(--text-xs);
  margin: 4px 0 0;
}
.cta.retry {
  background: var(--accent-strong);
  color: var(--whiteheat);
  border: 1px solid var(--accent-strong);
  border-radius: var(--radius-sm);
  padding: 6px 14px;
  cursor: pointer;
}
</style>
