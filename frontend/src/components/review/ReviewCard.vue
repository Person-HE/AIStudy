<script setup lang="ts">
// ReviewCard（T-075 规则 2；frontend §3.8）：LP title + due chip（过期档红签非焦虑词）+
// CTA 重新学（/learn/{lpId}，复用 learn/check 混合流在 learn 内）+ SelfReport 提交；
// kept/decayed 判定结果由页级横幅展示（complete 后本项移出列表）。
// 走时台化：卡面 k-card；due 签条=chip 语义（late 档用锈红 tokens 值）；
// 档位读数（iv）mono tabular。
import { RouterLink } from "vue-router";
import SelfReport from "./SelfReport.vue";
import { dueLabel, isOverdue, type ReviewItem } from "../../services/review";

const props = defineProps<{
  item: ReviewItem;
  submitting?: boolean;
  offline?: boolean;
}>();
const emit = defineEmits<{ (e: "send", item: ReviewItem, text: string): void }>();

function overdue(): boolean {
  return isOverdue(props.item.due_at);
}
</script>

<template>
  <div class="review-card k-card" data-testid="review-card">
    <div class="head">
      <span class="title">{{ item.lp.title }}</span>
      <span class="due-chip" :class="overdue() ? 'late' : 'ontime'" data-testid="due-chip">
        {{ overdue() ? "待复习" : "今日" }} · {{ dueLabel(item.due_at) }}
      </span>
      <span class="iv muted mono">{{ item.baseline_interval }}</span>
    </div>
    <div class="actions">
      <RouterLink class="relearn k-btn" :to="`/learn/${item.lp.lp_id}`" data-testid="relearn-link">
        重新学
      </RouterLink>
      <SelfReport
        class="grow"
        :busy="submitting"
        :disabled="offline"
        @send="(t: string) => emit('send', item, t)"
      />
    </div>
  </div>
</template>

<style scoped>
.review-card {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding: var(--space-3) var(--space-4);
  margin-bottom: var(--space-3);
}
.head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}
.title {
  font-size: var(--text-sm);
  font-weight: 600;
  flex: 1;
}
.due-chip {
  font-family: var(--font-num);
  font-variant-numeric: tabular-nums;
  font-size: var(--text-xs);
  border-radius: var(--radius-pill);
  padding: 0 var(--space-2);
  line-height: 1.8;
  white-space: nowrap;
}
.due-chip.late {
  /* 过期档红签（AC-014-2；用「待复习」，焦虑词不入字面量） */
  background: rgba(162, 38, 31, 0.07);
  color: var(--c-danger);
  border: 1px solid rgba(162, 38, 31, 0.45);
}
.due-chip.ontime {
  background: var(--c-surface);
  color: var(--c-ink-2);
  border: 1px solid var(--c-hairline);
}
.actions {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.relearn {
  align-self: flex-start;
}
.grow {
  align-self: stretch;
}
.iv {
  font-variant-numeric: tabular-nums;
}
.muted {
  font-size: var(--text-xs);
  color: var(--c-ink-2);
}
</style>
