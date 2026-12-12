<script setup lang="ts">
// ReviewCard（T-075 规则 2 · 检验式复习 2026-12-04）：LP title + due chip（过期档红签
// 非焦虑词）+ CTA 重新学（/learn/{lpId}）+ 「去检验」主按钮（/check/{lpId}）——
// 复习=对该点的一次检验（判定 mastered/not_mastered 由后端钩子自动结转本任务），
// 不再自述一句话（契约 §8 v2）。kept/decayed 反馈在检完成页与回访台重载后体现。
import { RouterLink } from "vue-router";
import { dueLabel, isOverdue, type ReviewItem } from "../../services/review";

const props = defineProps<{ item: ReviewItem }>();

function overdue(): boolean {
  return isOverdue(props.item.due_at);
}
</script>

<template>
  <!-- 委托单 slip（COMP-01 is-review）：[图钉(全局伪元素) | 编号+宋体标题+档位元信息 | 到期签条] -->
  <div class="slip review-card is-review" role="listitem" data-testid="review-card">
    <div class="slip__main">
      <p class="slip__no num">R-{{ item.review_task_id }} · LP-{{ item.lp.lp_id }}</p>
      <h3 class="slip__title">{{ item.lp.title }}</h3>
      <p class="slip__meta num">{{ item.baseline_interval }} 节点</p>
    </div>
    <span class="due-chip" :class="overdue() ? 'late' : 'ontime'" data-testid="due-chip">
      {{ overdue() ? "待复习" : "今日" }} · {{ dueLabel(item.due_at) }}
    </span>
    <div class="slip__actions">
      <RouterLink class="relearn linkbtn" :to="`/learn/${item.lp.lp_id}`" data-testid="relearn-link">
        重新学
      </RouterLink>
      <div class="check-row">
        <RouterLink
          class="check-cta btn btn-primary"
          :to="`/check/${item.lp.lp_id}`"
          data-testid="check-link"
        >
          去检验
        </RouterLink>
        <p class="check-hint muted">复习即检验：通过判定后本任务自动结转</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 委托单 is-review：虚线 warn 边（全局）+ 图钉（全局）+ 宋体标题 + mono 到期签条 */
.review-card.slip {
  align-items: start;
}

.slip__main {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.slip__no {
  font: 500 var(--fs-label) / 1.4 var(--mono);
  letter-spacing: 0.08em;
  color: var(--accent-deep);
}

/* 宋体标题：回访是知识面，可读性优先（委托单默认黑体标题在全局） */
.slip__title {
  font: 700 var(--fs-body) / 1.5 var(--body);
  overflow-wrap: anywhere;
}

.slip__meta {
  font: 400 var(--fs-label) / 1.5 var(--mono);
  letter-spacing: 0.06em;
  color: var(--muted);
}

/* 到期签条：late=危险旗（红签非焦虑词），ontime=今日中性签（mono 读数） */
.due-chip {
  justify-self: end;
  align-self: start;
  font: 500 var(--fs-label) / 1.8 var(--mono);
  font-variant-numeric: tabular-nums;
  padding: 2px var(--s2);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  background: var(--surface-2);
  color: var(--muted);
  white-space: nowrap;
}

.due-chip.late {
  color: var(--danger);
  border-color: var(--danger);
  background: var(--surface);
}

.due-chip.ontime {
  color: var(--accent-deep);
  border-color: var(--hairline);
  background: var(--surface-2);
}

/* 动作区：跨图钉列铺满单面（重新学链 + 去检验主按钮 + 检验式说明） */
.slip__actions {
  grid-column: 2 / -1;
  display: flex;
  flex-direction: column;
  gap: var(--s2);
}

.relearn {
  align-self: flex-start;
}

.check-row {
  display: grid;
  gap: var(--s1);
  justify-items: start;
}

.check-cta {
  min-width: 120px;
  justify-self: start;
}

.check-hint {
  font-size: var(--fs-label);
}
</style>
