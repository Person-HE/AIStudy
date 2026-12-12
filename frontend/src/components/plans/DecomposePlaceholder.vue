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
  <!-- 拆解中：虚线抽屉（.drawer-empty）内静场刻线条，无匀速闪烁 -->
  <div
    v-if="decompose.status === 'pending' || decompose.status === 'running'"
    class="skeleton drawer-empty"
    aria-busy="true"
  >
    <div class="bar w70"></div>
    <div class="bar w50"></div>
    <div class="bar w60"></div>
    <p class="hint label">AI 拆解中…</p>
  </div>
  <div v-else-if="decompose.status === 'failed'" class="failed">
    <EmptyState title="计划生成失败，可点重试">
      <button class="btn btn-ghost retry" type="button" @click="emit('retry')">重试</button>
    </EmptyState>
  </div>
</template>

<style scoped>
/* 刻线条：纸面斜纹静场（纯静态材料，不动效） */
.bar {
  height: var(--s3);
  border: 1px dashed var(--hairline);
  border-radius: var(--r-control);
  background: repeating-linear-gradient(
    45deg,
    var(--surface),
    var(--surface) 8px,
    var(--surface-2) 8px,
    var(--surface-2) 16px
  );
}

.w70 { width: 70%; }
.w50 { width: 50%; }
.w60 { width: 60%; }

.hint {
  margin: 0;
}
</style>
