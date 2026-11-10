<script setup lang="ts">
// SocraticMode（T-056 rule 1）：SSEChat 组装（turns 流；每轮 done 帧实时信号小字依据位）。
// opening=AI 首轮问题（开检响应下发，入场即首气泡）；后续每轮输入 → POST /turns。
// 走时台化：追问台——报时问答单（SSEChat）+ 信号依据小字（mono 刻字行）。
import SSEChat from "../common/SSEChat.vue";
import type { CheckMsg, CheckChatError } from "../../services/check";

const props = defineProps<{
  messages: CheckMsg[];
  streaming: string;
  busy: boolean;
  error?: CheckChatError | null;
  disabled?: boolean;
  signals?: { consistency: number; recall_completeness: number } | null;
  onSend: (text: string) => void;
}>();

const emit = defineEmits<{ (e: "retry"): void }>();
</script>

<template>
  <section class="socratic k-card" aria-label="追问检验">
    <SSEChat
      :messages="[...props.messages, ...(props.streaming ? [{ role: 'ai' as const, text: props.streaming, streaming: true }] : [])]"
      :sending="props.busy"
      :error="props.error"
      :disabled="props.disabled"
      :on-send="props.onSend"
      input-placeholder="谈谈你的理解…"
      @retry="emit('retry')"
    />
    <p v-if="props.signals" class="signals mono">
      实时信号：一致度 {{ Math.round(props.signals.consistency * 100) }}% · 完整度
      {{ Math.round(props.signals.recall_completeness * 100) }}%
    </p>
  </section>
</template>

<style scoped>
.socratic {
  padding: var(--space-3) var(--space-4);
}

.signals {
  margin: var(--space-2) 0 0;
  font-size: var(--text-xs);
  color: var(--c-ink-2);
}
</style>
