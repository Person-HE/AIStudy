<script setup lang="ts">
// ResultPanel（T-056 rule 3）：complete 回执结果页——mastered=落定徽章（✓ 静面，零数值激励）；
// not_mastered=回流说明+「重新学」CTA（跳 /learn/{lpId}，验收 3）；
// judge_signals/judge_summary 依据小字（R2 可视化；AI 判定据此，不神秘面）。
// 走时台化：回执铭牌——✓ 铭章盖印 + 判定依据刻字行 + 边签按钮。
import type { CompleteResp } from "../../services/check";

const props = defineProps<{
  completed: CompleteResp;
  lpId: number;
}>();

const emit = defineEmits<{
  (e: "relearn"): void;
  (e: "recheck"): void;
}>();

function pct(n: number): string {
  return `${Math.round(n * 100)}%`;
}
</script>

<template>
  <section class="result k-card" aria-label="检验结果">
    <template v-if="props.completed.result === 'mastered'">
      <div class="mastered" role="status">
        <span class="medal" aria-hidden="true">✓</span>
        <h3 class="headline">已掌握</h3>
        <p class="sub">这次检验达成了掌握标准</p>
      </div>
    </template>
    <template v-else>
      <div class="not-mastered" role="status">
        <h3 class="headline">还没掌握</h3>
        <p class="sub">有些地方讲得还不稳，回去再看一小段再来检即可</p>
        <button class="btn btn-primary relearn" type="button" @click="emit('relearn')">重新学</button>
      </div>
    </template>

    <!-- 依据小字（R2）：AI 判定可视依据——judge_summary 文+signals 数值，不神秘面 -->
    <div class="basis" data-testid="judge-basis">
      <p v-if="props.completed.judge_summary" class="summary">{{ props.completed.judge_summary }}</p>
      <p v-if="props.completed.judge_signals" class="signals mono">
        一致度 {{ pct(props.completed.judge_signals.consistency) }} · 完整度
        {{ pct(props.completed.judge_signals.recall_completeness) }} · 对话
        {{ props.completed.judge_signals.turns }} 轮 · 用时
        {{ Math.round(props.completed.judge_signals.latency_ms / 1000) }}s
      </p>
    </div>

    <button class="btn back" type="button" @click="emit('recheck')">回到待检</button>
  </section>
</template>

<style scoped>
.result {
  padding: var(--space-8) var(--space-6);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-3);
  text-align: center;
}

.mastered,
.not-mastered {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-2);
}

.medal {
  width: 52px;
  height: 52px;
  border-radius: var(--radius-pill);
  background: var(--c-primary);
  color: var(--c-surface);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: var(--text-xl);
  box-shadow: var(--shadow-capsule);
}

.headline {
  margin: 0;
  font-size: var(--text-lg);
  color: var(--c-ink);
}

.sub {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--c-ink-2);
}

.basis {
  border-top: 1px solid var(--c-hairline);
  padding-top: var(--space-3);
  width: 100%;
}

.summary {
  margin: 0 0 var(--space-1);
  font-size: var(--text-xs);
  color: var(--c-ink-2);
}

.signals {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--c-mark);
}

.back {
  padding: var(--space-2) var(--space-4);
  font-size: var(--text-xs);
}
</style>
