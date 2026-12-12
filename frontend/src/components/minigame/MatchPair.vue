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
/* 公会化：双列对牌材质换皮（呢绒台面上的纸面签）——概念签/解释签=纸面按键
   （金缘 hover、按下位金缘），提示与反馈=纸签条；配对逻辑/计分不动 */
.match-pair {
  display: flex;
  flex-direction: column;
  gap: var(--s3);
  min-width: 0;
}

.hint {
  margin: 0;
  align-self: flex-start;
  font: 500 var(--fs-label) / 1.8 var(--mono);
  padding: 0 var(--s2);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  background: var(--surface);
  color: var(--muted);
}

.cols {
  display: flex;
  gap: var(--s4);
  align-items: flex-start;
}

.left,
.right {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: var(--s2);
  list-style: none;
  padding: 0;
  margin: 0;
  min-width: 0;
}

.left-btn,
.right-btn {
  width: 100%;
  min-height: 44px;
  text-align: left;
  border: 1px solid var(--hairline);
  border-radius: var(--r-control);
  background: var(--surface);
  color: var(--ink);
  padding: var(--s2) var(--s3);
  font: 400 var(--fs-small) / 1.4 var(--body);
  cursor: pointer;
  transition: border-color var(--t-fast) var(--ease-soft), box-shadow var(--t-fast) var(--ease-soft);
}

/* 左列按下位：金缘 + 次纸面 */
.left-btn[aria-pressed="true"] {
  border-color: var(--accent-deep);
  background: var(--surface-2);
  box-shadow: 0 0 0 1px var(--accent-deep);
}

.left-btn:hover,
.right-btn:hover {
  border-color: var(--accent-deep);
  box-shadow: 0 1px 0 rgba(34, 26, 14, 0.12);
}

/* 配对反馈：纸签条（形状+文字双编码，呢绒/纸面均可读） */
.feedback {
  margin: 0;
  align-self: flex-start;
  font: 500 var(--fs-label) / 1.8 var(--mono);
  padding: 0 var(--s2);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  background: var(--surface);
}

.feedback.ok {
  color: var(--ok);
  border-color: rgba(61, 107, 79, 0.45);
}

.feedback.bad {
  color: var(--danger);
  border-color: rgba(162, 38, 31, 0.45);
}
</style>
