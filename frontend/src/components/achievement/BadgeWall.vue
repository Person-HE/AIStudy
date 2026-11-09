<script setup lang="ts">
// 徽章墙（T-063 规则 3）：以服务端 badges 字符串数组回读；未解锁灰显+锁 icon；
// 未解锁不显示达成进度（反焦虑红线，AC-011-2）。
import { computed } from "vue";

const props = defineProps<{ badges: string[] }>();
const known = [
  "first_master",
  "master_10",
  "master_50",
  "master_100",
  "streak_7",
  "check_pass_50",
  "review_keep_20",
  "goal_done",
];
const labels: Record<string, string> = {
  first_master: "首战告捷",
  master_10: "小成十点",
  master_50: "卓有成就",
  master_100: "学海无涯",
  streak_7: "七日绵延",
  check_pass_50: "出手不凡",
  review_keep_20: "温故知新",
  goal_done: "功成名就",
};
const cells = computed(() =>
  known.map((id) => ({ id, label: labels[id] ?? id, earned: props.badges.includes(id) })),
);
</script>

<template>
  <ul class="badge-wall" data-testid="badge-wall">
    <li v-for="c in cells" :key="c.id" :class="c.earned ? 'badge earned' : 'badge locked'">
      <svg v-if="c.earned" class="badge-icon" viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <path d="M8.5 12.5l2.4 2.4 4.8-5" fill="none" stroke-linecap="round" />
      </svg>
      <svg v-else class="badge-icon" viewBox="0 0 24 24" aria-hidden="true">
        <rect x="7" y="11" width="10" height="8" rx="1.5" />
        <path d="M9.5 11V8.5a2.5 2.5 0 0 1 5 0V11" fill="none" stroke-linecap="round" />
      </svg>
      <span>{{ c.label }}</span>
      <span v-if="!c.earned" class="locked-hint">未解锁</span>
    </li>
  </ul>
</template>

<style scoped>
.badge-wall {
  list-style: none;
  margin: 12px 0 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
}
.badge {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 10px 6px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-worn);
  background: var(--surface-paper);
  font-size: var(--text-xs);
  text-align: center;
}
.badge.earned {
  border-color: var(--accent);
  color: var(--accent-strong);
}
.badge.locked {
  color: var(--text-faint);
}
.badge-icon {
  width: 22px;
  height: 22px;
  fill: currentColor;
  stroke: currentColor;
}
.locked-hint {
  font-size: 10px;
}
@media (max-width: 520px) {
  .badge-wall {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
