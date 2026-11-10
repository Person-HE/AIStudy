<script setup lang="ts">
// UpcomingBar（T-075 规则 1/2；frontend §3.8）：upcoming 迷你 7 天条（GET /reviews/upcoming.items
// {lp_id,title,due_at}）；按 due 日聚合计数渲染 MM/DD·N 徽标条；首页徽标复用。
// 走时台化：日程签条——pill 刻签（hairline 细边 + mono MM/DD 读数 + 黄铜计数）。
import { computed } from "vue";
import { RouterLink } from "vue-router";
import { isOverdue, type UpcomingItem } from "../../services/review";

const props = defineProps<{ items: UpcomingItem[]; at?: Date }>();
const base = computed(() => props.at ?? new Date());

const dayDots = computed(() => {
  const days = new Map<string, number>();
  for (const it of props.items) {
    const d = new Date(it.due_at);
    const key = `${String(d.getMonth() + 1).padStart(2, "0")}/${String(d.getDate()).padStart(2, "0")}`;
    days.set(key, (days.get(key) ?? 0) + 1);
  }
  return [...days.entries()].map(([label, count]) => ({ label, count }));
});

function nextLink(): string {
  const first = props.items[0];
  return first ? `/learn/${first.lp_id}` : "/plan";
}
</script>

<template>
  <div class="upcoming-bar" data-testid="upcoming-bar">
    <span class="bar-title muted">未来 7 天</span>
    <template v-if="dayDots.length > 0">
      <RouterLink
        v-for="dot in dayDots"
        :key="dot.label"
        class="dot"
        :to="nextLink()"
        :title="`${dot.count} 项待复习`"
      >
        {{ dot.label }}<b>{{ dot.count }}</b>
      </RouterLink>
    </template>
    <span v-else class="muted none">暂无排期</span>
  </div>
</template>

<style scoped>
.upcoming-bar {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}
.bar-title {
  margin-right: 2px;
}
.dot {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  border: 1px solid var(--c-hairline);
  border-radius: var(--radius-pill);
  padding: 0 var(--space-2);
  font-family: var(--font-num);
  font-variant-numeric: tabular-nums;
  font-size: var(--text-xs);
  line-height: 1.8;
  color: var(--c-primary);
  text-decoration: none;
  background: var(--c-surface);
  transition: border-color var(--dur-1) var(--ease-soft), box-shadow var(--dur-1) var(--ease-soft);
}
.dot:hover {
  border-color: rgba(149, 112, 31, 0.55);
  box-shadow: var(--shadow-plate);
}
.dot b {
  color: var(--c-brass-deep);
}
.none {
  font-size: var(--text-xs);
}
.muted {
  font-size: var(--text-xs);
  color: var(--c-ink-2);
}
</style>
