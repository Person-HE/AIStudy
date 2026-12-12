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
  <!-- 即将到来签条行：label 题行 + mono MM/DD 读数与计数 chip（按 due 日聚合，数据结构不变） -->
  <div class="upcoming-bar" data-testid="upcoming-bar">
    <p class="bar-title label">未来 7 天</p>
    <template v-if="dayDots.length > 0">
      <div class="chips">
        <RouterLink
          v-for="dot in dayDots"
          :key="dot.label"
          class="dot"
          :to="nextLink()"
          :title="`${dot.count} 项待复习`"
        >
          {{ dot.label }}<b>{{ dot.count }}</b>
        </RouterLink>
      </div>
    </template>
    <span v-else class="muted none">暂无排期</span>
  </div>
</template>

<style scoped>
.upcoming-bar {
  display: grid;
  gap: var(--s2);
  justify-items: start;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--s2);
}

.dot {
  display: inline-flex;
  align-items: center;
  gap: var(--s1);
  min-height: 36px;
  padding: 4px 12px;
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  background: var(--surface-2);
  font: 500 var(--fs-small) / 1.4 var(--mono);
  font-variant-numeric: tabular-nums;
  color: var(--ink);
  text-decoration: none;
  transition: border-color var(--t-fast) var(--ease-soft);
}

.dot:hover {
  border-color: var(--accent-deep);
}

.dot b {
  font-weight: 700;
  color: var(--accent-deep);
}

.none {
  font-size: var(--fs-small);
}

.muted {
  font-size: var(--fs-small);
  color: var(--muted);
}
</style>
