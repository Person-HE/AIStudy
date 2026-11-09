<script setup lang="ts">
// UpcomingBar（T-075 规则 1/2；frontend §3.8）：upcoming 迷你 7 天条（GET /reviews/upcoming.items
// {lp_id,title,due_at}）；按 due 日聚合计数渲染 MM/DD·N 徽标条；首页徽标复用。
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
  gap: 6px;
  flex-wrap: wrap;
}
.bar-title {
  margin-right: 2px;
}
.dot {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-full);
  padding: 2px 10px;
  font-size: var(--text-xs);
  color: var(--accent-strong);
  text-decoration: none;
  background: var(--surface-paper);
}
.dot b {
  font-size: 11px;
  color: var(--anneal);
}
.none {
  font-size: var(--text-xs);
}
.muted {
  color: var(--text-faint);
}
</style>
