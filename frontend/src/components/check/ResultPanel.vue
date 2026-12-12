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
  <!-- 公会化：回执铭牌（纸面）——判定通过=签名时刻：蜡封「掌握」章落于面板
       （全局 stampin：scale 2.2→1 + rotate -12°→-8°，700ms ease-out；reduced-motion 静态呈现）；
       未过=「需复习」回落语义（warn 虚线，文案原样）；依据小字（R2）不神秘面。
       CompleteResp 无真实 XP/属性增长数据 → 不放经验条（零假）。 -->
  <section class="result k-card" aria-label="检验结果">
    <div v-if="props.completed.result === 'mastered'" class="verdict is-mastered" role="status">
      <div class="verdict-text">
        <h3 class="headline">已掌握</h3>
        <p class="sub">这次检验达成了掌握标准</p>
      </div>
      <span class="stamp" aria-hidden="true">掌握</span>
    </div>
    <div v-else class="verdict is-review" role="status">
      <h3 class="headline">还没掌握</h3>
      <p class="sub">有些地方讲得还不稳，回去再看一小段再来检即可</p>
      <button class="btn btn-primary relearn" type="button" @click="emit('relearn')">重新学</button>
    </div>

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

    <button class="btn btn-ghost back" type="button" @click="emit('recheck')">回到待检</button>
  </section>
</template>

<style scoped>
/* 回执铭牌布局（纸面材质来自全局 k-card）：判定块 → 依据刻字行 → 边签 */
.result {
  padding: var(--s5);
  display: grid;
  gap: var(--s4);
  align-content: start;
}

.verdict {
  display: grid;
  gap: var(--s2);
  align-items: center;
}

/* 判定通过：文左章右的非对称主块 */
.verdict.is-mastered {
  grid-template-columns: minmax(0, 1fr) auto;
  gap: var(--s4);
}

.verdict-text {
  display: grid;
  gap: var(--s1);
}

/* 判定未过：需复习回落语义（warn 虚线），文案原样 */
.verdict.is-review {
  border: 1px dashed var(--warn);
  padding: var(--s4);
}

.headline {
  margin: 0;
  font: 900 var(--fs-h2) / 1.25 var(--display);
  letter-spacing: -0.01em;
  color: var(--ink);
}

.sub {
  margin: 0;
  font-size: var(--fs-small);
  color: var(--muted);
}

.relearn {
  justify-self: start;
}

/* ── 签名时刻：蜡封「掌握」章 ──
   全局 @keyframes stampin（styles/app.css）：scale 2.2→1 + rotate -12°→-8°，
   700ms ease-out（--stamp）；reduced-motion 由全局降级规则静态呈现终态 */
.stamp {
  width: 92px;
  height: 92px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--seal);
  color: var(--surface);
  font: 900 22px / 1 var(--display);
  rotate: -8deg;
  box-shadow: 0 2px 0 rgba(34, 26, 14, 0.25);
  pointer-events: none;
  animation: stampin var(--stamp) var(--ease-out) both;
}

.basis {
  border-top: 1px solid var(--hairline);
  padding-top: var(--s3);
  display: grid;
  gap: var(--s1);
}

.summary {
  margin: 0;
  font-size: var(--fs-small);
  color: var(--muted);
}

.signals {
  margin: 0;
  font: 500 var(--fs-label) / 1.6 var(--mono);
  color: var(--muted);
}

.back {
  justify-self: start;
}

@media (max-width: 900px) {
  .verdict.is-mastered {
    grid-template-columns: 1fr;
  }

  .stamp {
    justify-self: end;
  }
}
</style>
