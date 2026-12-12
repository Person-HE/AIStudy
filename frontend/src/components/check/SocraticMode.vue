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
/* 公会化：试炼台·追问台——纸面主块（k-card），问答流沿用执事对话语言（SSEChat/ChatBubble），
   信号依据=mono 刻字行（虚线 hairline 之上） */
.socratic {
  padding: var(--s4) var(--s5);
  display: grid;
  gap: var(--s3);
}

.signals {
  margin: 0;
  padding-top: var(--s2);
  border-top: 1px dashed var(--hairline);
  font: 500 var(--fs-label) / 1.6 var(--mono);
  letter-spacing: 0.04em;
  color: var(--muted);
}
</style>
