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
  <div class="bubble-row" :class="role === 'user' ? 'is-user' : 'is-ai'">
    <div class="bubble k-card">
      <span class="text">{{ text }}</span>
      <span v-if="streaming" class="cursor" aria-hidden="true">▍</span>
    </div>
  </div>
</template>

<style scoped>
.bubble-row {
  display: flex;
}

.bubble-row.is-user {
  justify-content: flex-end;
}

.bubble {
  max-width: 78%;
  padding: var(--space-2) var(--space-3);
  white-space: pre-wrap;
  word-break: break-word;
}

.is-user .bubble {
  background: var(--c-primary);
  color: var(--c-surface);
  border-color: var(--c-primary);
}

.is-ai .bubble {
  background: var(--c-surface);
}

.cursor {
  color: var(--c-primary);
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
