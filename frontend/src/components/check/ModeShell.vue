<script setup lang="ts">
// ModeShell（T-056 rule 2）：检页顶栏——mode chip + 中止/结束检验动作位。
// mode_source=user：「你选择的模式 ▾ 可改」（R3 覆盖入口；切换=POST 开检更新同一
// check_id，T-051 rule 5）；mode_source=ai：「AI 为你选择：{mode}」（不可改——flows §6.1）。
// 「结束检验」= COMP-03 表冠落锤件（05-设计文档 §10 落点清单：check 页主提交按钮）。
// 走时台化：检台檐板——模式签条（user=黄铜缘选中签 / ai=刻字签）+ 右端动作位。
import StrikeButton from "../common/StrikeButton.vue";
import type { CheckMode } from "../../services/check";

const props = defineProps<{
  mode: string;
  modeSource: "ai" | "user";
  busy?: boolean;
  completing?: boolean;
  offline?: boolean;
}>();

const emit = defineEmits<{
  (e: "mode-change", mode: CheckMode): void;
  (e: "abort-request"): void;
  (e: "end-request"): void;
}>();

const MODE_LABELS: Record<string, string> = {
  socratic: "苏格拉底追问",
  feynman: "费曼复述",
  quiz: "选择题",
  game: "小游戏",
};

function label(mode: string): string {
  return MODE_LABELS[mode] ?? mode;
}
</script>

<template>
  <!-- 公会化：检台檐板（呢绒侧栏）——模式签条 + 副本门票列（COMP-05：撕口票 stub 虚线
       撕裂线 + mono 模式编号 + 黑体模式名；hover 右移 4px / active 下压 2px）。
       mode_source=ai：推荐票金缘 is-loud、票列整体不可改（flows §6.1，切换逻辑不变）；
       当前票禁点=与原 select 同值不触发 change 的口径一致。 -->
  <aside class="mode-shell velvet" aria-label="检验模式与动作">
    <div class="shell-chip">
      <span v-if="props.modeSource === 'user'" class="chip is-await user-chip">
        你选择的模式：{{ label(props.mode) }} ▾ 可改
      </span>
      <span v-else class="chip ai-chip">AI 为你选择：{{ label(props.mode) }}</span>
    </div>

    <ul class="tickets" role="group" aria-label="切换检验模式">
      <li v-for="(text, key, i) in MODE_LABELS" :key="key">
        <button
          class="ticket"
          :class="{ 'is-loud': props.mode === key }"
          type="button"
          :aria-pressed="props.mode === key"
          :disabled="props.modeSource === 'ai' || props.busy || props.mode === key"
          @click="emit('mode-change', key as CheckMode)"
        >
          <span class="ticket__stub num" aria-hidden="true">模式 {{ ["A", "B", "C", "D"][i] }}</span>
          <span class="ticket__name">{{ text }}</span>
        </button>
      </li>
    </ul>

    <div class="shell-actions">
      <StrikeButton
        label="结束检验"
        hint=""
        :disabled="props.busy || props.completing || props.offline"
        @strike="emit('end-request')"
      />
      <button
        class="k-btn danger"
        type="button"
        :disabled="props.busy || props.completing || props.offline"
        @click="emit('abort-request')"
      >
        中止检验
      </button>
    </div>
  </aside>
</template>

<style scoped>
/* 檐板布局（呢绒材质来自全局 .velvet）：签条 → 门票列 → 动作位 纵排 */
.mode-shell {
  position: sticky;
  top: var(--s4);
  padding: var(--s4);
  display: grid;
  gap: var(--s4);
  align-content: start;
}

.shell-chip {
  display: flex;
  flex-wrap: wrap;
  gap: var(--s2);
}

/* AI 刻字签：虚线缘（user 选中签的金缘由全局 .chip.is-await 提供） */
.ai-chip {
  border-style: dashed;
}

/* 副本门票列：撕口票（stub 虚线撕裂线 + mono 编号 + 黑体模式名） */
.tickets {
  display: grid;
  gap: var(--s2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.ticket {
  width: 100%;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: var(--s3);
  text-align: left;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-control);
  padding: var(--s2) var(--s3);
  box-shadow: 0 1px 0 rgba(34, 26, 14, 0.12);
  transition: transform var(--t-fast) var(--ease-out), border-color var(--t-fast) var(--ease-soft);
}

.ticket__stub {
  align-self: stretch;
  display: grid;
  place-items: center;
  padding-right: var(--s2);
  border-right: 2px dashed var(--hairline);
  font: 500 var(--fs-label) / 1.2 var(--mono);
  letter-spacing: 0.06em;
  color: var(--muted);
  white-space: nowrap;
}

.ticket__name {
  font: 700 var(--fs-body) / 1.3 var(--display);
  color: var(--ink);
}

/* 票态：hover 右移 4px / active 下压 2px（≤120ms） */
.ticket:hover:not(:disabled) {
  transform: translateX(4px);
}

.ticket:active:not(:disabled) {
  transform: translateX(4px) translateY(2px);
  box-shadow: inset 0 2px 0 rgba(0, 0, 0, 0.12);
}

/* 当前票/推荐票：金缘渐染（is-loud 语言） */
.ticket.is-loud {
  border-color: var(--accent-deep);
  background: linear-gradient(90deg, rgba(192, 143, 46, 0.12), var(--surface) 55%);
  box-shadow: 0 0 0 1px var(--accent-deep), 0 2px 6px rgba(34, 26, 14, 0.12);
}

.ticket:disabled {
  opacity: 0.55;
  cursor: not-allowed;
  transform: none;
}

/* 推荐票/当前票保持金缘可读（不可点≠不可读） */
.ticket.is-loud:disabled {
  opacity: 1;
  cursor: default;
}

/* 动作位：落锤 + 中止（呢绒缝线分隔） */
.shell-actions {
  display: grid;
  gap: var(--s3);
  justify-items: center;
  border-top: 1px solid var(--guild-line);
  padding-top: var(--s4);
}

.shell-actions .k-btn {
  width: 100%;
  justify-content: center;
}
</style>
