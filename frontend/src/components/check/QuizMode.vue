<script setup lang="ts">
// QuizMode（T-056 rule 1）：题面+选项（开检响应 content.questions），逐题 POST answers
// （通过 emit('answer') 由检 flow 收口），correct 即时反馈（answers prop chip）。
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
.questions {
  display: flex;
  flex-direction: column;
  gap: 14px;
  list-style: none;
  padding: 12px 14px;
  margin: 0;
}
.q-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.stem {
  margin: 0;
  font-size: 14px;
}
.options {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 8px;
  list-style: none;
  padding: 0;
  margin: 0;
}
.option {
  width: 100%;
  text-align: left;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-worn);
  background: var(--surface-paper);
  padding: 8px 10px;
  font-size: var(--text-xs);
  cursor: pointer;
}
.option[aria-pressed="true"] {
  border-color: var(--accent-strong);
  background: color-mix(in oklch, var(--accent) 10%, var(--surface-paper));
}
.feedback {
  font-size: var(--text-xs);
}
.feedback.ok {
  color: var(--accent-strong);
}
.feedback.bad {
  color: var(--rust);
}
</style>
