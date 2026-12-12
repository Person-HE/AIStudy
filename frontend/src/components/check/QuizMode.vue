<script setup lang="ts">
// QuizMode（T-056 rule 1）：题面+选项（开检响应 content.questions），逐题 POST answers
// （通过 emit('answer') 由检 flow 收口），correct 即时反馈（answers prop chip）。
// 走时台化：题牌列——题干 15 字 + 选项刻线按键（aria-pressed=按下的指针位），
// 对错反馈=中性「答对了/答错了」签（零数值激励——红线）。
import EmptyState from "../common/EmptyState.vue";

export interface CheckQuestion {
  qid: string;
  stem: string;
  options: string[];
}
export interface AnswerMark {
  index: number;
  correct: boolean;
}

const props = defineProps<{
  questions: CheckQuestion[];
  answers?: Record<string, AnswerMark>;
  answeringQid?: string;
  offline?: boolean;
}>();

const emit = defineEmits<{ (e: "answer", payload: { qid: string; answer_index: number }): void }>();

function pick(e: Event): void {
  const el = e.currentTarget as HTMLElement;
  const qid = el.dataset.qid ?? "";
  const idx = Number(el.dataset.idx ?? "-1");
  if (!qid || idx < 0 || props.offline || props.answeringQid) return;
  emit("answer", { qid, answer_index: idx });
}
</script>

<template>
  <section class="quiz-mode k-card" aria-label="选择题检验">
    <EmptyState
      v-if="props.questions.length === 0"
      title="暂无题目"
      message="题面生成缺失，请重新开检"
    />
    <ol v-else class="questions">
      <li v-for="q in props.questions" :key="q.qid" class="q-item">
        <p class="stem">{{ q.stem }}</p>
        <ul class="options">
          <li v-for="(opt, idx) in q.options" :key="idx">
            <button
              class="option"
              type="button"
              :data-qid="q.qid"
              :data-idx="idx"
              :aria-pressed="props.answers?.[q.qid]?.index === idx"
              @click="pick"
            >
              {{ opt }}
            </button>
          </li>
        </ul>
        <span
          v-if="props.answers?.[q.qid]"
          class="feedback"
          :class="props.answers[q.qid].correct ? 'ok' : 'bad'"
          role="status"
        >
          {{ props.answers[q.qid].correct ? "答对了" : "答错了" }}
        </span>
      </li>
    </ol>
  </section>
</template>

<style scoped>
/* 公会化：试炼台·客观题——纸面题牌列（k-card 材质来自全局），题干黑体、
   选项=纸签按键（金缘 hover / 按下位），对错=中性签条（零数值激励） */
.quiz-mode {
  padding: var(--s4) var(--s5);
  display: grid;
  gap: var(--s4);
}

.questions {
  display: flex;
  flex-direction: column;
  gap: var(--s4);
  list-style: none;
  padding: 0;
  margin: 0;
}

.q-item {
  display: flex;
  flex-direction: column;
  gap: var(--s2);
  padding-bottom: var(--s4);
  border-bottom: 1px solid var(--hairline);
}

.q-item:last-child {
  border-bottom: 0;
  padding-bottom: 0;
}

.stem {
  margin: 0;
  font: 700 var(--fs-body) / 1.5 var(--display);
  color: var(--ink);
}

.options {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: var(--s2);
  list-style: none;
  padding: 0;
  margin: 0;
}

.option {
  width: 100%;
  min-height: 44px;
  text-align: left;
  border: 1px solid var(--hairline);
  border-radius: var(--r-control);
  background: var(--surface);
  padding: var(--s2) var(--s3);
  font: 400 var(--fs-small) / 1.4 var(--body);
  color: var(--ink);
  cursor: pointer;
  transition: border-color var(--t-fast) var(--ease-soft), box-shadow var(--t-fast) var(--ease-soft),
    transform var(--t-fast) var(--ease-out);
}

.option:hover {
  border-color: var(--accent-deep);
  box-shadow: 0 1px 0 rgba(34, 26, 14, 0.12);
}

.option:active {
  transform: translateY(2px);
}

/* 按下位：金缘 + 次纸面 */
.option[aria-pressed="true"] {
  border-color: var(--accent-deep);
  background: var(--surface-2);
  box-shadow: 0 0 0 1px var(--accent-deep);
}

/* 对错反馈：纸签条（形状+文字双编码） */
.feedback {
  align-self: flex-start;
  font: 500 var(--fs-label) / 1.8 var(--mono);
  padding: 0 var(--s2);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  background: var(--surface-2);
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
