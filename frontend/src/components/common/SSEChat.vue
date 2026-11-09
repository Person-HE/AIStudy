<script setup lang="ts">
// SSEChat（T-045 规则 1；frontend-design §4）：诊断/答疑/检对话共用壳。
// 职责（视图+环内交互）：消息流渲染（token 增量=streaming 尾气泡+闪烁光标）、
// error 事件内嵌卡片（InlineError+重试；OUT_OF_KB_SCOPE 帧顶层 suggestions 列表）、
// 发送中禁用输入。流生命周期由父级流服务驱动（Diagnose/qa/check 各自组装）；
// 断线重连 Last-Event-ID：父级重开时回传 handle.lastEventId（sse.ts 已承载请求头）。
import { ref } from "vue";
import ChatBubble from "../diagnosis/ChatBubble.vue";
import { ERROR_CODES } from "../../services/errors";

export interface SSEChatMsg {
  role: "user" | "ai";
  text: string;
  streaming?: boolean;
}

export interface SSEChatError {
  code: string;
  message: string;
  /** T-044 OUT_OF_KB_SCOPE：帧顶层建议库（{kb_id,name}） */
  suggestions?: { kb_id: number; name: string }[];
}

const props = defineProps<{
  messages: SSEChatMsg[];
  sending?: boolean;
  error?: SSEChatError | null;
  disabled?: boolean; // 离线等父级禁用（离线文案由父级 OfflineBanner 承担）
  onSend: (text: string) => void;
  inputPlaceholder?: string;
}>();

const emit = defineEmits<{ (e: "retry"): void }>();

const draft = ref("");

function send(): void {
  const text = draft.value.trim();
  if (!text || props.sending || props.disabled) return; // 空不发；发送中禁用（规则 1）
  draft.value = "";
  props.onSend(text);
}
</script>

<template>
  <div class="ssechat">
    <div class="messages" role="log" aria-live="polite">
      <ChatBubble
        v-for="(m, i) in props.messages"
        :key="i"
        :role="m.role"
        :text="m.text"
        :streaming="m.streaming"
      />
    </div>

    <!-- InlineError：不截断历史（贴在流下方）；越范围附建议库列表（AC-008-2） -->
    <div v-if="props.error" class="inline-error" role="alert">
      <p class="err-text">
        {{ props.error.message || ERROR_CODES[props.error.code] || "出错了，请重试" }}
      </p>
      <ul v-if="props.error.suggestions?.length" class="suggestions">
        <li v-for="s in props.error.suggestions" :key="s.kb_id">{{ s.name }}</li>
      </ul>
      <button class="cta retry" type="button" @click="emit('retry')">重试</button>
    </div>

    <div class="chat-input">
      <input
        type="text"
        :placeholder="props.inputPlaceholder ?? '输入你的问题…'"
        :disabled="props.sending || props.disabled"
        :aria-disabled="props.sending || props.disabled"
        :value="draft"
        @input="draft = ($event.target as HTMLInputElement).value"
        @keydown.enter.prevent="send"
      />
      <button
        class="cta send"
        type="button"
        :disabled="props.sending || props.disabled"
        @click="send"
      >
        发送
      </button>
    </div>
  </div>
</template>

<style scoped>
.messages {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 8px 0;
}
.messages :deep(.cursor) {
  animation: ssechat-blink 1s step-end infinite; /* 规则 1 光标闪烁（仅光标，内容区无动效） */
}
@keyframes ssechat-blink {
  from {
    opacity: 1;
  }
  to {
    opacity: 0;
  }
}
.inline-error {
  background: color-mix(in oklch, var(--rust) 8%, var(--surface-paper));
  border: 1px solid color-mix(in oklch, var(--rust) 24%, var(--surface-paper));
  color: var(--rust);
  border-radius: var(--radius-md);
  padding: 10px 12px;
  font-size: var(--text-xs);
}
.err-text {
  margin: 0 0 4px;
}
.suggestions {
  margin: 0 0 8px;
  padding-left: 18px;
  font-size: var(--text-xs);
}
.cta.retry {
  background: var(--accent-strong);
  color: var(--whiteheat);
  border: 1px solid var(--accent-strong);
  border-radius: var(--radius-sm);
  padding: 4px 12px;
  cursor: pointer;
}
.chat-input {
  display: flex;
  gap: 8px;
  padding-top: 4px;
}
.chat-input input {
  flex: 1;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-worn);
  padding: 8px 10px;
  font-size: var(--text-sm);
}
.chat-input input:disabled {
  background: var(--surface);
}
.cta.send {
  background: var(--accent-strong);
  color: var(--whiteheat);
  border: 1px solid var(--accent-strong);
  border-radius: var(--radius-sm);
  padding: 8px 16px;
  cursor: pointer;
}
.cta.send:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
</style>
