<script setup lang="ts">
// 学习者档案内嵌区块（S1 只读预览，挂在 Records 页）：
// 认知向量四条刻度 + 会话态 chip + 画像标签 + 24h/1h 行为读数。
// 红线：零动效（正文/读数面）；零数值激励；无排名/超越类文案；零假数据（空态「—」）。
import { computed, onMounted } from "vue";
import {
  METRIC_LABELS,
  SESSION_STATE_LABELS,
  VECTOR_LABELS,
  createLearnerPanel,
  type LearnerPanelState,
} from "../../services/learner";

const panel = createLearnerPanel();
const state: LearnerPanelState = panel.state;

onMounted(() => {
  panel.load();
});

function pct(v: number | undefined): string {
  if (v === undefined) return "—";
  return `${Math.round(Math.min(1, Math.max(0, v)) * 100)}%`;
}

function barWidth(v: number | undefined): string {
  if (v === undefined) return "0%";
  return `${Math.round(Math.min(1, Math.max(0, v)) * 100)}%`;
}

function stateLabel(): string {
  const s = state.learnerState?.session_state;
  return s ? (SESSION_STATE_LABELS[s] ?? s) : "—";
}

function bucketTotal(bucket: { counts: Record<string, number> }): number {
  return Object.values(bucket.counts).reduce((a, b) => a + b, 0);
}

/** 时间线桶计数 → 柱高百分比（max 归一；空窗全 0）。 */
const timelineBars = computed<{ label: string; h: number; total: number }[]>(() => {
  const tl = state.timeline;
  if (!tl) return [];
  const totals = tl.buckets.map(bucketTotal);
  const max = Math.max(1, ...totals);
  return tl.buckets.map((b, i) => ({
    label: b.bucket_start.slice(11, 16),
    h: Math.round((totals[i] / max) * 100),
    total: totals[i],
  }));
});

function metricValue(key: string): string {
  const m = state.profile?.metrics;
  if (!m || m[key] === undefined) return "—";
  return String(m[key]);
}

function hasData(): boolean {
  return state.learnerState !== null;
}
</script>

<template>
  <section class="learner-block panel" data-testid="learner-card">
    <div class="learner-head">
      <h2 class="col-title">学习者档案</h2>
      <p class="muted head-note">实时状态 · 只读预览（S1）</p>
    </div>

    <p v-if="state.errorCode" class="muted error-line">
      状态暂不可读（{{ state.errorCode }}），稍后自动重试
    </p>
    <p v-else-if="state.loading && !hasData()" class="muted load-line">读取中…</p>

    <template v-if="hasData()">
      <div class="state-row">
        <span class="state-chip num" :data-state="state.learnerState?.session_state">
          {{ stateLabel() }}
        </span>
        <span class="muted state-hint">当前会话态</span>
      </div>

      <div class="vector-grid">
        <div v-for="v in VECTOR_LABELS" :key="v.key" class="vector-row">
          <span class="vector-label">{{ v.label }}</span>
          <span class="vector-track" aria-hidden="true">
            <span class="vector-fill" :style="{ width: barWidth(state.learnerState?.vector[v.key]) }"></span>
          </span>
          <span class="vector-value num">{{ pct(state.learnerState?.vector[v.key]) }}</span>
        </div>
      </div>

      <div class="timeline-area">
        <p class="muted area-title">
          最近 1 小时行为 · 共 {{ state.timeline?.event_total ?? 0 }} 条
        </p>
        <div class="timeline-bars" aria-hidden="true">
          <span
            v-for="(bar, i) in timelineBars"
            :key="i"
            class="tl-bar"
            :style="{ height: `${Math.max(bar.total > 0 ? 8 : 2, bar.h)}%` }"
            :title="`${bar.label} · ${bar.total} 条`"
          ></span>
        </div>
      </div>

      <div v-if="state.profile && state.profile.tags.length > 0" class="tags-row">
        <span v-for="tag in state.profile.tags" :key="tag" class="tag-chip">{{ tag }}</span>
      </div>

      <div class="metrics-row">
        <span v-for="m in METRIC_LABELS" :key="m.key" class="metric-item">
          <span class="metric-label">{{ m.label }}</span>
          <span class="metric-value num">{{ metricValue(m.key) }}</span>
        </span>
      </div>
    </template>
  </section>
</template>

<style scoped>
.learner-block {
  grid-column: 1 / -1;
  display: grid;
  gap: var(--s4);
  align-content: start;
}
.learner-head {
  display: flex;
  align-items: baseline;
  gap: var(--s4);
}
.head-note {
  margin: 0;
}
.col-title {
  font: 700 var(--fs-small) / 1.4 var(--mono);
  letter-spacing: 0.08em;
  color: var(--ink);
  padding-bottom: var(--s2);
  border-bottom: 2px solid var(--ink);
}
.error-line,
.load-line {
  margin: 0;
}

/* 会话态 chip：mono 刻线描边，五态仅边框/墨色区分（零动效） */
.state-row {
  display: flex;
  align-items: center;
  gap: var(--s3);
}
.state-chip {
  display: inline-block;
  padding: 4px 12px;
  font: 600 var(--fs-label) / 1.4 var(--mono);
  letter-spacing: 0.1em;
  color: var(--ink);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  background: var(--surface-2);
}
.state-chip[data-state="flow"] {
  border-color: var(--accent-deep);
  color: var(--accent-deep);
}
.state-hint {
  margin: 0;
}

/* 认知向量：四行刻线轨道读数 */
.vector-grid {
  display: grid;
  gap: var(--s2);
}
.vector-row {
  display: grid;
  grid-template-columns: 48px 1fr 48px;
  gap: var(--s3);
  align-items: center;
}
.vector-label {
  font: 600 var(--fs-label) / 1.4 var(--mono);
  color: var(--muted);
}
.vector-track {
  display: block;
  height: 6px;
  background: var(--line);
  border-radius: 3px;
  overflow: hidden;
}
.vector-fill {
  display: block;
  height: 100%;
  background: var(--ink);
  border-radius: 3px;
}
.vector-value {
  font: 600 var(--fs-label) / 1 var(--mono);
  text-align: right;
  color: var(--ink);
}

/* 时间线：12 根静置柱（零动效，title 提示读数） */
.timeline-area {
  display: grid;
  gap: var(--s2);
}
.area-title {
  margin: 0;
  font-size: var(--fs-small);
}
.timeline-bars {
  display: flex;
  align-items: flex-end;
  gap: 4px;
  height: 48px;
  padding: var(--s2);
  background: var(--surface-2);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
}
.tl-bar {
  flex: 1;
  min-height: 2px;
  background: var(--muted);
  border-radius: 1px;
}

/* 画像标签 + 指标读数条 */
.tags-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--s2);
}
.tag-chip {
  padding: 3px 10px;
  font: 600 var(--fs-label) / 1.4 var(--mono);
  color: var(--accent-deep);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  background: var(--surface-2);
}
.metrics-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--s5);
}
.metric-item {
  display: grid;
  gap: 2px;
}
.metric-label {
  font: 600 var(--fs-label) / 1.4 var(--mono);
  color: var(--muted);
}
.metric-value {
  font: 700 var(--fs-body) / 1 var(--display);
  color: var(--ink);
}
</style>
