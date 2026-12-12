<!-- FocusOverlay（T-085 rule 2，L2 强介入全屏浅遮罩）：popup/minigame 由 focus 响应驱动
     （intervention_id=B27③ 契约字段，回执由服务层 dismiss 经 §9 events 回传）；
     两 CTA「回到学习」「玩个小游戏」+ 右上×；游戏面板（RecallPanel）在 T-086 挂载。
     走时台化：罩面=--c-bg 半透明 + 微磨砂；卡片/面板用 .k-card 检修摆位，kind 用 .chip 签条。 -->
<script setup lang="ts">
import type { FocusOverlayState } from "../../stores/session";

defineProps<{
  overlay: FocusOverlayState;
  playing: boolean;
}>();

const emit = defineEmits<{ dismiss: []; play: [] }>();

// kind 签条文案表：渲染文本与旧版逐字一致（映射走对象字面量，模板零内联三元）
const KIND_META = {
  popup: { tab: "", label: "拉回提醒", title: "回来继续学习吧" },
  minigame: { tab: "is-await", label: "小游戏拉回", title: "来一局 1 分钟小游戏？" },
} as const;
</script>

<template>
  <div class="focus-overlay" role="dialog" aria-modal="true">
    <div v-if="!playing" class="overlay-card k-card">
      <button class="overlay-close" type="button" aria-label="关闭并回执" @click="emit('dismiss')">
        ×
      </button>
      <div class="overlay-head">
        <span :class="KIND_META[overlay.kind].tab" class="overlay-kind chip">{{ KIND_META[overlay.kind].label }}</span>
        <h2 class="overlay-title block-title">{{ KIND_META[overlay.kind].title }}</h2>
      </div>
      <p class="overlay-text">{{ overlay.text }}</p>
      <div class="overlay-ctas">
        <button class="cta-learn btn btn-ghost" type="button" @click="emit('dismiss')">回到学习</button>
        <button class="cta-play btn btn-primary" type="button" @click="emit('play')">玩个小游戏</button>
      </div>
    </div>
    <div v-else class="overlay-panel k-card">
      <slot name="panel" />
    </div>
  </div>
</template>

<style scoped>
.focus-overlay {
  position: fixed;
  inset: 0;
  z-index: 70;
  display: flex;
  align-items: center;
  justify-content: center;
}

/* 罩面：呢绒深底（guild-deep 90% 遮罩）+ 微磨砂 */
.focus-overlay::before {
  content: "";
  position: absolute;
  inset: 0;
  background: rgba(34, 54, 43, 0.9);
  backdrop-filter: blur(2px);
}

/* 中央纸面介入卡/面板：材质由 .k-card 提供，这里只管摆位 */
.overlay-card,
.overlay-panel {
  position: relative;
  z-index: 1;
}

.overlay-card {
  width: min(360px, calc(100% - var(--s5) * 2));
  padding: var(--s5) var(--s5) var(--s4);
}

/* mono 关闭钮（×=回执） */
.overlay-close {
  position: absolute;
  top: var(--s2);
  right: var(--s2);
  width: var(--s5);
  height: var(--s5);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  background: none;
  color: var(--muted);
  cursor: pointer;
  font-family: var(--mono);
  font-size: var(--fs-body);
  line-height: 1;
  padding: 0;
  transition: color var(--t-fast) var(--ease-soft);
}

.overlay-close:hover {
  color: var(--ink);
}

.overlay-head {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--s2);
}

.overlay-title {
  margin: 0;
}

/* 执事台词：宋体 */
.overlay-text {
  font-family: var(--body);
  font-size: var(--fs-body);
  color: var(--ink);
  margin: var(--s3) 0 var(--s4);
}

.overlay-ctas {
  display: flex;
  flex-wrap: wrap;
  gap: var(--s3);
}

.overlay-panel {
  width: min(460px, calc(100% - var(--s5) * 2));
  padding: var(--s5);
}
</style>
