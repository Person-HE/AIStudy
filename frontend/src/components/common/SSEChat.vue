<script setup lang="ts">
// SSEChat（T-045 规则 1）：诊断/答疑/检对话共用壳。
// 职责（视图+环内交互）：消息流渲染（token 增量=streaming 尾气泡+闪烁光标）、
// error 事件内嵌卡片（重试；OUT_OF_KB_SCOPE 帧顶层 suggestions 列表）、
// 发送中禁用输入。流生命周期由父级流服务驱动（Diagnose/qa/check 各自组装）；
// 断线重连 Last-Event-ID：父级重开时回传 handle.lastEventId（sse.ts 已承载请求头）。
// 走时台化：对话=报时问答单——气泡即报时签（surface 冷面 + hairline），光标 blink 由 ChatBubble 承担；
// 输入区=发问孔位（input + 主钮），error 卡=检修单（banner.is-error 语义，历史不截断）。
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

    <!-- 检修单：不截断历史（贴在流下方）；越范围附建议库列表（AC-008-2） -->
    <div v-if="props.error" class="inline-error banner is-error">
      <p class="err-text">
        {{ props.error.message || ERROR_CODES[props.error.code] || "出错了，请重试" }}
      </p>
      <ul v-if="props.error.suggestions?.length" class="suggestions">
        <li v-for="s in props.error.suggestions" :key="s.kb_id">{{ s.name }}</li>
      </ul>
      <button class="btn retry-btn" type="button" @click="emit('retry')">重试</button>
    </div>

    <div class="chat-input">
      <input
        class="input"
        type="text"
        :placeholder="props.inputPlaceholder ?? '输入你的问题…'"
        :disabled="props.sending || props.disabled"
        :aria-disabled="props.sending || props.disabled"
        :value="draft"
        @input="draft = ($event.target as HTMLInputElement).value"
        @keydown.enter.prevent="send"
      />
      <button
        class="btn btn-primary send-btn"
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
.ssechat {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.messages {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding: var(--space-1) 0;
}

.inline-error {
  align-items: flex-start;
}

.err-text {
  margin: 0;
}

.suggestions {
  margin: var(--space-1) 0 var(--space-2);
  padding-left: 20px;
  font-size: var(--fs-label);
}

.retry-btn {
  padding: var(--space-1) var(--space-3);
}

.chat-input {
  display: flex;
  gap: var(--space-2);
  padding-top: var(--space-1);
}

.chat-input .input {
  flex: 1;
}

.chat-input input:disabled {
  opacity: 0.5;
}
</style>
