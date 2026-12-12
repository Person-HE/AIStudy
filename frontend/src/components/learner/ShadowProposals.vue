<script setup lang="ts">
// 智能体影子提案内嵌区块（S2，挂在 Records 页学习者档案之后）：
// 最近影子提案列表（key 标签 + 依据 + 会话态 + 影子徽标）。只读零写、零动效。
// 红线：executed 恒 0 展示为「影子」，不给执行入口（放权归 S4/S5）。
import { computed, onMounted } from "vue";
import { proposalLabel, createAgentPanel, type AgentPanelState } from "../../services/agent";

const panel = createAgentPanel();
const state: AgentPanelState = panel.state;

onMounted(() => {
  panel.load(10);
});

/** 确认档提案确认入口（仅 autonomy=confirm 且未执行显示）。 */
async function onConfirm(id: number): Promise<void> {
  await panel.confirm(id);
}

const items = computed(() => state.proposals?.items ?? []);

function stateLabel(s: string | null): string {
  const map: Record<string, string> = {
    flow: "专注流",
    normal: "平稳",
    distracted: "易分心",
    fatigued: "疲劳",
    frustrated: "受挫",
  };
  return s ? (map[s] ?? s) : "—";
}

function timeLabel(iso: string): string {
  return iso.slice(11, 16); // HH:MM（UTC）
}

function hasContent(): boolean {
  return items.value.length > 0;
}
</script>

<template>
  <section class="shadow-block panel" data-testid="shadow-card">
    <div class="shadow-head">
      <h2 class="col-title">智能体提案</h2>
      <span class="shadow-badge">自动档执行 · 台账可回放</span>
    </div>

    <p v-if="state.errorCode" class="muted error-line">
      提案暂不可读（{{ state.errorCode }}），稍后自动重试
    </p>
    <p v-else-if="state.loading && !state.proposals" class="muted load-line">读取中…</p>
    <p v-else-if="!hasContent()" class="muted empty-line">
      暂无提案——智能体在会话态变化时才会拟一条，安心学习即可
    </p>

    <ul v-if="hasContent()" class="proposal-list">
      <li v-for="p in items" :key="p.id" class="proposal-item">
        <div class="item-top">
          <span class="item-key">{{ proposalLabel(p.key_name) }}</span>
          <span class="exec-badge" :data-executed="p.executed">
            {{ p.executed ? "已执行" : p.autonomy_level === "confirm" ? "待确认" : "影子" }}
          </span>
          <span v-if="p.trigger_state" class="item-state">{{ stateLabel(p.trigger_state) }}</span>
          <span class="item-time num" aria-hidden="true">{{ timeLabel(p.created_at) }}</span>
        </div>
        <p class="item-reason muted">{{ p.reason }}</p>
        <button
          v-if="!p.executed && p.autonomy_level === 'confirm'"
          type="button"
          class="confirm-btn"
          @click="onConfirm(p.id)"
        >
          确认执行
        </button>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.shadow-block {
  grid-column: 1 / -1;
  display: grid;
  gap: var(--s3);
  align-content: start;
}
.shadow-head {
  display: flex;
  align-items: baseline;
  gap: var(--s4);
}
.col-title {
  font: 700 var(--fs-small) / 1.4 var(--mono);
  letter-spacing: 0.08em;
  color: var(--ink);
  padding-bottom: var(--s2);
  border-bottom: 2px solid var(--ink);
}
.shadow-badge {
  font: 600 var(--fs-label) / 1.4 var(--mono);
  letter-spacing: 0.06em;
  color: var(--accent-deep);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  padding: 2px 10px;
  background: var(--surface-2);
}
.error-line,
.load-line,
.empty-line {
  margin: 0;
}
.proposal-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
}
.proposal-item {
  padding: var(--s3) 0;
  border-bottom: 1px solid var(--hairline);
}
.proposal-item:last-child {
  border-bottom: 0;
}
.item-top {
  display: flex;
  align-items: baseline;
  gap: var(--s3);
}
.item-key {
  font: 700 var(--fs-body) / 1.4 var(--display);
  color: var(--ink);
}
.exec-badge {
  font: 600 var(--fs-label) / 1.4 var(--mono);
  letter-spacing: 0.06em;
  padding: 1px 8px;
  border-radius: var(--r-chip);
  border: 1px solid var(--hairline);
  color: var(--muted);
  background: var(--surface-2);
}
.exec-badge[data-executed="true"] {
  color: var(--accent-deep);
  border-color: var(--accent-deep);
}
.item-state {
  font: 600 var(--fs-label) / 1.4 var(--mono);
  color: var(--muted);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  padding: 1px 8px;
  background: var(--surface-2);
}
.item-time {
  margin-left: auto;
  font: 600 var(--fs-label) / 1 var(--mono);
  color: var(--muted);
}
.item-reason {
  margin: var(--s1, 4px) 0 0;
}
.confirm-btn {
  margin-top: var(--s2);
  padding: 6px 16px;
  font: 600 var(--fs-label) / 1.4 var(--mono);
  letter-spacing: 0.08em;
  color: var(--surface);
  background: var(--guild-deep);
  border: 1px solid var(--guild-deep);
  border-radius: var(--r-chip);
  cursor: pointer;
}
.confirm-btn:hover {
  background: var(--ink);
  border-color: var(--ink);
}
</style>
