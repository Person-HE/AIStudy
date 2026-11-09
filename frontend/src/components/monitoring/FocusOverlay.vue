<!-- FocusOverlay（T-085 rule 2，L2 强介入全屏浅遮罩）：popup/minigame 由 focus 响应驱动
     （intervention_id=B27③ 契约字段，回执由服务层 dismiss 经 §9 events 回传）；
     两 CTA「回到学习」「玩个小游戏」+ 右上×；游戏面板（RecallPanel）在 T-086 挂载。 -->
<script setup lang="ts">
import type { FocusOverlayState } from "../../stores/session";

defineProps<{
  overlay: FocusOverlayState;
  playing: boolean;
}>();

const emit = defineEmits<{ dismiss: []; play: [] }>();
</script>

<template>
  <div class="focus-overlay" role="dialog" aria-modal="true">
    <div v-if="!playing" class="overlay-card">
      <button class="overlay-close" type="button" aria-label="关闭并回执" @click="emit('dismiss')">
        ×
      </button>
      <div class="overlay-head">
        <span class="overlay-kind">{{ overlay.kind === "minigame" ? "小游戏拉回" : "拉回提醒" }}</span>
        <h2 class="overlay-title">{{ overlay.kind === "minigame" ? "来一局 1 分钟小游戏？": "回来继续学习吧" }}</h2>
      </div>
      <p class="overlay-text">{{ overlay.text }}</p>
      <div class="overlay-ctas">
        <button class="cta-learn" type="button" @click="emit('dismiss')">回到学习</button>
        <button class="cta-play" type="button" @click="emit('play')">玩个小游戏</button>
      </div>
    </div>
    <div v-else class="overlay-panel">
      <slot name="panel" />
    </div>
  </div>
</template>

<style scoped>
.focus-overlay {
  position: fixed;
  inset: 0;
  z-index: 70;
  background: color-mix(in oklch, oklch(0% 0 0) 40%, transparent);
  display: flex;
  align-items: center;
  justify-content: center;
}
.overlay-card {
  position: relative;
  background: var(--surface-paper);
  border-radius: var(--radius-md);
  padding: 24px;
  max-width: 360px;
  text-align: center;
}
.overlay-close {
  position: absolute;
  top: 8px;
  right: 10px;
  border: none;
  background: none;
  cursor: pointer;
  color: var(--text-faint);
  font-size: 18px;
}
.overlay-kind {
  color: var(--text-faint);
  font-size: var(--text-xs);
}
.overlay-title {
  margin: 4px 0 8px;
  font-size: 18px;
  color: var(--text-primary);
}
.overlay-text {
  color: var(--text-primary);
  margin: 0 0 16px;
}
.overlay-ctas {
  display: flex;
  gap: 12px;
  justify-content: center;
}
.cta-learn {
  background: var(--accent-strong);
  color: var(--whiteheat);
  border: 1px solid var(--accent-strong);
  border-radius: var(--radius-sm);
  padding: 8px 14px;
  cursor: pointer;
}
.cta-play {
  border: 1px solid var(--anneal);
  background: var(--surface-paper);
  color: var(--anneal);
  border-radius: var(--radius-sm);
  padding: 8px 14px;
  cursor: pointer;
}
.overlay-panel {
  position: relative;
  background: var(--surface-paper);
  border-radius: var(--radius-md);
  padding: 24px;
  max-width: 460px;
}
</style>
