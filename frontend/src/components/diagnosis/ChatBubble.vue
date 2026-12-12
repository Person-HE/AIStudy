<script setup lang="ts">
// ChatBubble（T-027 规则 1）：对话流气泡——user 右/ai 左，纯展示无业务。
// 走时台化：气泡=报时签（问答单）。ai 签=surface 冷面（面板语义）、user 签=黄铜实底；
// streaming 光标 ▍ blink（chat 组件动效白名单参照，仅光标）。
withDefaults(
  defineProps<{ role: "user" | "ai"; text: string; streaming?: boolean }>(),
  { streaming: false },
);
</script>

<template>
  <!-- 公会化：NPC 对话窗——ai 句=纸面（蜡封圆章+宋体台词），user 句=呢绒底反白 -->
  <div class="bubble-row" :class="role === 'user' ? 'is-user' : 'is-ai'">
    <span class="mark" aria-hidden="true">
      <span class="seal-dot"></span>
      <span class="who">{{ role === "user" ? "你" : "执事" }}</span>
    </span>
    <div class="bubble" :class="role === 'user' ? 'velvet' : 'plate'">
      <span class="text">{{ text }}</span>
      <span v-if="streaming" class="cursor" aria-hidden="true">▍</span>
    </div>
  </div>
</template>

<style scoped>
.bubble-row {
  display: flex;
  align-items: flex-start;
  gap: var(--s2);
}

/* user 句：靠右，角色标随之翻到右侧 */
.bubble-row.is-user {
  flex-direction: row-reverse;
}

/* 角色标记：蜡封小圆章 + mono 名牌 */
.mark {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding-top: 3px;
}

.seal-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.is-ai .seal-dot {
  background: var(--seal);
  box-shadow: var(--bevel), 0 1px 2px rgba(34, 26, 14, 0.25);
}

.is-user .seal-dot {
  background: var(--guild);
  box-shadow: var(--bevel), 0 1px 2px rgba(34, 26, 14, 0.25);
}

.who {
  font: 600 var(--fs-label) / 1.4 var(--mono);
  letter-spacing: 0.1em;
  color: var(--muted);
}

.bubble {
  max-width: 78%;
  padding: var(--s2) var(--s3);
  white-space: pre-wrap;
  word-break: break-word;
}

/* 纸面台词（plate）收小圆角为签条感 */
.is-ai .bubble {
  border-radius: var(--r-chip);
}

/* 呢绒台词（velvet）同收 */
.is-user .bubble {
  border-radius: var(--r-chip);
}

.cursor {
  color: var(--accent-deep);
  animation: bubble-blink 1s step-end infinite; /* 规则 1 光标闪烁（仅光标） */
}

@keyframes bubble-blink {
  from {
    opacity: 1;
  }
  to {
    opacity: 0;
  }
}
</style>
