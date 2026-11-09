<script setup lang="ts">
// ModeShell（T-056 rule 2）：检页顶栏——mode chip + 中止/结束检验动作位。
// mode_source=user：「你选择的模式 ▾ 可改」（R3 覆盖入口；切换=POST 开检更新同一
// check_id，T-051 rule 5）；mode_source=ai：「AI 为你选择：{mode}」（不可改——flows §6.1）。
// 「结束检验」= COMP-03 锤击确认件（05-设计文档 §8 落点清单：check 页主提交按钮）。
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
        <span class="chip user-chip">你选择的模式：{{ label(props.mode) }} ▾ 可改</span>
        <label class="mode-select">
          <span class="visually-hidden">切换模式</span>
          <select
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
  gap: 10px;
  padding: 10px 14px;
}
.left {
  display: flex;
  align-items: center;
  gap: 8px;
}
.chip {
  border-radius: var(--radius-worn);
  padding: 3px 10px;
  font-size: 12px;
}
.user-chip {
  background: color-mix(in oklch, var(--accent) 14%, var(--surface-paper));
  color: var(--accent-strong);
}
.ai-chip {
  background: color-mix(in oklch, var(--anneal) 14%, var(--surface-paper));
  color: var(--anneal);
}
.mode-select select {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-worn);
  font-size: 12px;
  padding: 3px 6px;
}
.right {
  display: flex;
  gap: 8px;
}
.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}
</style>
