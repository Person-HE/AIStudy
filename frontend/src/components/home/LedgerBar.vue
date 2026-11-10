<script setup lang="ts">
// LedgerBar（T-111 UX-012；契约 §13；走时台页底账簿铭条）：
// 今日锤击/连续天数/下一炉——真实数据源（records/range + reviews/upcoming），
// 缺位一律「--」（C8 零假）；本组件只承接父级预格式化读数字符串。
withDefaults(
  defineProps<{ hitsText: string; streakText: string; dueText: string }>(),
  { hitsText: "--", streakText: "--", dueText: "--" },
);
</script>

<template>
  <footer class="ledger-bar k-card" data-testid="ledger-bar">
    <span class="ledger-item">今日锤击 <b class="ledger-num">{{ hitsText }}</b> 次</span>
    <span class="ledger-sep" aria-hidden="true">·</span>
    <span class="ledger-item">连续 <b class="ledger-num">{{ streakText }}</b> 天</span>
    <span class="ledger-sep" aria-hidden="true">·</span>
    <span class="ledger-item">下一炉 <b class="ledger-num">{{ dueText }}</b></span>
  </footer>
</template>

<style scoped>
.ledger-bar {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-4);
  background: var(--c-plate);
  font-size: var(--text-sm);
  color: var(--c-ink-2);
  margin-top: auto;
}

.ledger-item {
  white-space: nowrap;
}

.ledger-num {
  font-family: var(--font-num);
  font-variant-numeric: tabular-nums;
  font-weight: 700;
  color: var(--c-ink);
}

.ledger-sep {
  color: var(--c-mark);
}
</style>
