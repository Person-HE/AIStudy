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
  <!-- 账簿读数（执事对话框页脚）：锤击/连续/下一炉，缺位「--」零假 -->
  <footer class="ledger-bar" data-testid="ledger-bar">
    <p class="ledger-line">
      <span class="ledger-item">今日锤击 <b class="ledger-num num">{{ hitsText }}</b> 次</span>
      <span class="ledger-sep" aria-hidden="true">·</span>
      <span class="ledger-item">连续 <b class="ledger-num num">{{ streakText }}</b> 天</span>
      <span class="ledger-sep" aria-hidden="true">·</span>
      <span class="ledger-item">下一炉 <b class="ledger-num num">{{ dueText }}</b></span>
    </p>
  </footer>
</template>

<style scoped>
/* 账簿：执事对话框底部的虚线账目行（mono 读数） */
.ledger-bar {
  border-top: 1px dashed var(--hairline);
  padding-top: var(--s3);
}

.ledger-line {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--s1) var(--s2);
  font: 400 var(--fs-label)/1.8 var(--mono);
  letter-spacing: 0.04em;
  color: var(--muted);
}

.ledger-item {
  white-space: nowrap;
}

.ledger-num {
  font-weight: 700;
  color: var(--ink);
}

.ledger-sep {
  color: var(--muted);
  opacity: 0.6;
}
</style>
