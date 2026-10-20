<script setup lang="ts">
// FeynmanMode（T-056 rule 1）：文本复述框+「讲完了」提交→AI 指卡点（turns 流同
// SocraticMode，区别在输入形态=多行复述而非逐句问答）；实时信号小字依据位（R2）。
import { ref } from "vue";
import ChatBubble from "../diagnosis/ChatBubble.vue";
import { ERROR_CODES } from "../../services/errors";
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
const draft = ref("");

function submit(): void {
  const text = draft.value.trim();
  if (!text || props.busy || props.disabled) return;
  draft.value = "";
  props.onSend(text);
}
</script>

<template>
  <section class="feynman k-card" aria-label="费曼复述检验">
    <div class="messages" role="log" aria-live="polite">
      <template v-for="(m, i) in props.messages" :key="i">
        <ChatBubble :role="m.role" :text="m.text" :streaming="m.streaming" />
      </template>
      <ChatBubble v-if="props.streaming" role="ai" :text="props.streaming" streaming />
    </div>

    <div v-if="props.error" class="inline-error" role="alert">
      <p class="err-text">
        {{ props.error.message || ERROR_CODES[props.error.code] || "出错了，请重试" }}
      </p>
      <button class="cta retry" type="button" @click="emit('retry')">重试</button>
    </div>

    <div class="restate">
      <textarea
        v-model="draft"
        rows="3"
        placeholder="用自己的话把这个小点讲一遍…"
        :disabled="props.busy || props.disabled"
      ></textarea>
      <button
        class="cta done"
        type="button"
        :disabled="props.busy || props.disabled || !draft.trim()"
        @click="submit"
      >
        讲完了
      </button>
    </div>
    <p v-if="props.signals" class="signals">
      实时信号：一致度 {{ Math.round(props.signals.consistency * 100) }}% · 完整度
      {{ Math.round(props.signals.recall_completeness * 100) }}%
    </p>
  </section>
</template>

<style scoped>
.feynman {
  padding: 10px 14px;
}
.messages {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 8px 0;
}
.inline-error {
  background: #fff1f0;
  border: 1px solid #ff4d4f;
  color: #a8071a;
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 13px;
  margin-bottom: 8px;
}
.err-text {
  margin: 0 0 4px;
}
.cta.retry {
  background: var(--color-primary);
  color: #fff;
  border: none;
  border-radius: 6px;
  padding: 4px 12px;
  cursor: pointer;
}
.restate {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}
.restate textarea {
  flex: 1;
  border: 1px solid #d9d9d9;
  border-radius: 6px;
  padding: 8px 10px;
  font-size: 14px;
  resize: vertical;
}
.restate textarea:disabled {
  background: #f5f5f5;
}
.cta.done {
  background: var(--color-primary);
  color: #fff;
  border: none;
  border-radius: 6px;
  padding: 8px 16px;
  cursor: pointer;
}
.cta.done:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.signals {
  margin: 6px 0 0;
  font-size: 12px;
  color: #666;
}
</style>
