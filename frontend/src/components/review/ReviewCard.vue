<script setup lang="ts">
// ReviewCard（T-075 规则 2；frontend §3.8）：LP title + due chip（逾期红标非焦虑词）+
// CTA 重新学（/learn/{lpId}，复用 learn/check 混合流在 learn 内）+ SelfReport 提交；
// kept/decayed 判定结果由页级横幅展示（complete 后本项移出列表）。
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
      <span class="iv muted">{{ item.baseline_interval }}</span>
    </div>
    <div class="actions">
      <RouterLink class="relearn k-btn secondary" :to="`/learn/${item.lp.lp_id}`" data-testid="relearn-link">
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
  gap: 8px;
  padding: 10px 12px;
  margin-bottom: 10px;
}
.head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.title {
  font-size: 14px;
  font-weight: 600;
  flex: 1;
}
.due-chip {
  font-size: var(--text-xs);
  border-radius: var(--radius-worn);
  padding: 2px 10px;
  white-space: nowrap;
}
.due-chip.late {
  /* 逾期红标（AC-014-2；用「待复习」非「落后/超期」焦虑词） */
  background: color-mix(in oklch, var(--rust) 8%, var(--surface-paper));
  color: var(--rust);
  border: 1px solid color-mix(in oklch, var(--rust) 24%, var(--surface-paper));
}
.due-chip.ontime {
  background: var(--surface);
  color: var(--text-secondary);
}
.actions {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.relearn {
  align-self: flex-start;
}
.grow {
  align-self: stretch;
}
.muted {
  color: var(--text-faint);
  font-size: var(--text-xs);
}
</style>
