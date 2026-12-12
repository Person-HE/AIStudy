<script setup lang="ts">
// FeynmanMode（T-056 rule 1）：文本复述框+「讲完了」提交→AI 指卡点（turns 流同
// SocraticMode，区别在输入形态=多行复述而非逐句问答）；实时信号小字依据位（R2）。
// 走时台化：复述台——报时纪录行（复述气签）+ 刻线复述稿纸 + 黄铜主钮。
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

    <div v-if="props.error" class="inline-error banner is-error" role="alert">
      <p class="err-text">
        {{ props.error.message || ERROR_CODES[props.error.code] || "出错了，请重试" }}
      </p>
      <button class="btn retry" type="button" @click="emit('retry')">重试</button>
    </div>

    <div class="restate">
      <textarea
        v-model="draft"
        class="input"
        rows="3"
        placeholder="用自己的话把这个小点讲一遍…"
        :disabled="props.busy || props.disabled"
      ></textarea>
      <button
        class="btn btn-primary done"
        type="button"
        :disabled="props.busy || props.disabled || !draft.trim()"
        @click="submit"
      >
        讲完了
      </button>
    </div>
    <p v-if="props.signals" class="signals mono">
      实时信号：一致度 {{ Math.round(props.signals.consistency * 100) }}% · 完整度
      {{ Math.round(props.signals.recall_completeness * 100) }}%
    </p>
  </section>
</template>

<style scoped>
/* 公会化：试炼台·复述台——纸面主块（k-card）：执事/用户气泡（ChatBubble 同语言）+
   刻线复述稿纸（textarea）+ 呢绒主钮；信号依据=mono 刻字行 */
.feynman {
  padding: var(--s4) var(--s5);
  display: grid;
  gap: var(--s3);
}

.messages {
  display: flex;
  flex-direction: column;
  gap: var(--s2);
  padding: var(--s1) 0;
}

.inline-error {
  margin-bottom: 0;
}

.err-text {
  margin: 0;
}

.restate {
  display: flex;
  gap: var(--s2);
  align-items: flex-start;
}

.restate .input {
  flex: 1;
  resize: vertical;
}

.restate .done {
  flex: 0 0 auto;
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
