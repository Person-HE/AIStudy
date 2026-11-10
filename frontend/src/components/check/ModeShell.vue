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
  <header class="mode-shell k-card">
    <div class="left">
      <template v-if="props.modeSource === 'user'">
        <span class="chip is-await user-chip">你选择的模式：{{ label(props.mode) }} ▾ 可改</span>
        <label class="mode-select">
          <span class="visually-hidden">切换模式</span>
          <select
            class="input"
            :value="props.mode"
            :disabled="props.busy"
            @change="emit('mode-change', ($event.target as HTMLSelectElement).value as CheckMode)"
          >
            <option v-for="(text, key) in MODE_LABELS" :key="key" :value="key">{{ text }}</option>
          </select>
        </label>
      </template>
      <span v-else class="chip ai-chip">AI 为你选择：{{ label(props.mode) }}</span>
    </div>
    <div class="right">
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
  </header>
</template>

<style scoped>
.mode-shell {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  padding: var(--space-3) var(--space-4);
  flex-wrap: wrap;
}

.left {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.user-chip {
  border-color: rgba(149, 112, 31, 0.55);
}

.ai-chip {
  border-style: dashed;
}

.mode-select select {
  font-size: var(--text-xs);
  padding: var(--space-1) var(--space-2);
}

.right {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.right .k-btn {
  padding: var(--space-2) var(--space-3);
}

.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}
</style>
