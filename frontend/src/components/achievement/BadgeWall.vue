<script setup lang="ts">
// 徽章墙（T-063 规则 3）：以服务端 badges 字符串数组回读；未解锁灰显+锁 icon；
// 未解锁不显示达成进度（反焦虑红线，AC-011-2）。
// 走时台化：小刻牌——plate 底 + hairline 边；earned 黄铜描边 + 铬印勾徽，locked 整牌降显 0.45。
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
  <ul class="badge-wall" data-testid="badge-wall" aria-label="徽章墙">
    <li
      v-for="c in cells"
      :key="c.id"
      :class="c.earned ? 'badge earned seal-badge' : 'badge locked seal-badge is-empty'"
    >
      <span class="seal-badge__stamp" aria-hidden="true">{{ c.earned ? c.label.slice(0, 2) : "？" }}</span>
      <span class="seal-badge__name">{{ c.label }}</span>
      <span v-if="!c.earned" class="label locked-hint">未解锁</span>
    </li>
  </ul>
</template>

<style scoped>
.badge-wall {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--s5) var(--s3);
}

/* locked 整位降显（形状编码：is-empty 虚线空章由共享 .seal-badge 承担） */
.badge.locked {
  opacity: 0.45;
}

/* 宋体徽章名 */
.seal-badge__name {
  font: 700 var(--fs-small)/1.4 var(--body);
  color: var(--ink);
}

.badge.locked .seal-badge__name {
  color: var(--muted);
}

@media (max-width: 520px) {
  .badge-wall {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
