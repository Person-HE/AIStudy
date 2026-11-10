<script setup lang="ts">
// MatchPair（T-057 rule 1）：概念-解释配对——配对题转为选择 answer_index
// （左列=题集 stem，右列=题集 options 倒序展开，pairEntries 映射服务端判定键）。
// 选中左列题面后点右列解释 → emit('answer',{qid, answer_index})，由父级发 POST answers。
// 走时台化：双列对牌——左列概念签（选中=黄铜缘按下位），右列解释签（冷面）；
// 配对反馈=中性「配对了/配错了」（零数值激励——rule 3）。
import { ref } from "vue";
import EmptyState from "../../components/common/EmptyState.vue";
import { pairEntries, type GameQuestion } from "./match";

export interface GameAnswer {
  index: number;
  correct: boolean;
}

const props = defineProps<{
  questions: GameQuestion[];
  answers?: Record<string, GameAnswer>;
}>();

const emit = defineEmits<{ (e: "answer", payload: { qid: string; answer_index: number }): void }>();

const selected = ref<string>("");
const lastAnswered = ref<string>("");

function selectQuestion(qid: string): void {
  selected.value = qid;
}

function chooseOpt(e: Event): void {
  const el = e.currentTarget as HTMLElement;
  const qid = el.dataset.qid ?? "";
  const idx = Number(el.dataset.idx ?? "-1");
  if (!qid || idx < 0) return;
  selected.value = "";
  lastAnswered.value = qid;
  emit("answer", { qid, answer_index: idx });
}
</script>

<template>
  <EmptyState v-if="props.questions.length === 0" title="暂无题目" message="题面生成缺失，请重新开检" />
  <div v-else class="match-pair">
    <p class="hint">先点左列概念，再在右列点它对应的解释</p>
    <div class="cols">
      <ol class="left">
        <li v-for="q in props.questions" :key="q.qid">
          <button
            class="left-btn"
            type="button"
            :data-qid="q.qid"
            :aria-pressed="selected === q.qid"
            @click="selectQuestion(q.qid)"
          >
            {{ q.stem }}
          </button>
        </li>
      </ol>
      <ul class="right">
        <li v-for="en in pairEntries(props.questions)" :key="`${en.qid}-${en.idx}`">
          <button
            class="right-btn"
            type="button"
            :data-qid="en.qid"
            :data-idx="en.idx"
            @click="chooseOpt"
          >
            {{ en.text }}
          </button>
        </li>
      </ul>
    </div>
    <p
      v-if="lastAnswered && props.answers?.[lastAnswered]"
      class="feedback"
      :class="props.answers?.[lastAnswered]?.correct ? 'ok' : 'bad'"
      role="status"
    >
      {{ props.answers?.[lastAnswered]?.correct ? "配对了" : "配错了" }}
    </p>
  </div>
</template>

<style scoped>
.match-pair {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.hint {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--c-ink-2);
}

.cols {
  display: flex;
  gap: var(--space-4);
  align-items: flex-start;
}

.left,
.right {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  list-style: none;
  padding: 0;
  margin: 0;
}

.left-btn,
.right-btn {
  width: 100%;
  text-align: left;
  border: 1px solid var(--c-hairline);
  background: var(--c-surface);
  color: var(--c-ink);
  border-radius: var(--radius-plate);
  padding: var(--space-2) var(--space-3);
  cursor: pointer;
  font-size: var(--text-xs);
  transition: border-color var(--dur-1) var(--ease-soft), box-shadow var(--dur-1) var(--ease-soft);
}

.left-btn[aria-pressed="true"] {
  border-color: var(--c-primary);
  background: var(--c-plate);
}

.left-btn:hover,
.right-btn:hover {
  border-color: rgba(149, 112, 31, 0.55);
  box-shadow: var(--shadow-plate);
}

.feedback {
  margin: 0;
  font-size: var(--text-xs);
  font-family: var(--font-num);
}

.feedback.ok {
  color: var(--c-ok);
}

.feedback.bad {
  color: var(--c-danger);
}
</style>
