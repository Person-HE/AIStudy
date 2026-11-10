<script setup lang="ts">
// QuizFruit（T-057 rule 1）：选项=摘果签；题面=题集 stem，果签=题集 options。
// 选中即通过 emit('answer') 交给父级（GameMode→check flow→POST answers {qid, answer_index}），
// 组件自身不发网；对错反馈 reads answers prop（即时中性签条，零数值激励——rule 3）。
// 走时台化：果签=黄铜描边小签（按下内旋一笔），题面=刻字题头。
import { computed } from "vue";
import EmptyState from "../../components/common/EmptyState.vue";

export interface GameQuestion {
  qid: string;
  stem: string;
  options: string[];
}
export interface GameAnswer {
  index: number;
  correct: boolean;
}

const props = defineProps<{
  questions: GameQuestion[];
  answers?: Record<string, GameAnswer>;
}>();

const emit = defineEmits<{ (e: "answer", payload: { qid: string; answer_index: number }): void }>();

const isEmpty = computed(() => props.questions.length === 0);

function pick(qid: string, idx: number): void {
  emit("answer", { qid, answer_index: idx });
}

function pickByAttrs(e: Event): void {
  const el = e.currentTarget as HTMLElement;
  const qid = el.dataset.qid ?? "";
  const idx = Number(el.dataset.idx ?? "-1");
  if (qid && idx >= 0) pick(qid, idx);
}
</script>

<template>
  <EmptyState v-if="isEmpty" title="暂无题目" message="题面生成缺失，请重新开检" />
  <ol v-else class="fruit-questions">
    <li v-for="q in props.questions" :key="q.qid" class="q-item">
      <p class="stem" data-stem>{{ q.stem }}</p>
      <ul class="fruits">
        <li v-for="(opt, idx) in q.options" :key="idx" class="fruit-item">
          <button
            class="fruit"
            type="button"
            :data-qid="q.qid"
            :data-idx="idx"
            :aria-pressed="props.answers?.[q.qid]?.index === idx"
            @click="pickByAttrs"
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
</template>

<style scoped>
.fruit-questions {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  list-style: none;
  padding: 0;
  margin: 0;
}

.q-item {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding-bottom: var(--space-3);
  border-bottom: 1px solid var(--c-hairline);
}

.stem {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--c-ink);
}

.fruits {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  list-style: none;
  padding: 0;
  margin: 0;
}

.fruit {
  border: 1px solid rgba(149, 112, 31, 0.55);
  color: var(--c-brass-deep);
  background: var(--c-surface);
  border-radius: var(--radius-pill);
  padding: var(--space-1) var(--space-4);
  cursor: pointer;
  font-size: var(--text-xs);
  transition: box-shadow var(--dur-1) var(--ease-soft), transform var(--dur-2) var(--ease-press);
}

.fruit:hover {
  box-shadow: var(--shadow-plate);
}

.fruit:active {
  transform: scale(0.97);
}

.fruit[aria-pressed="true"] {
  background: var(--c-plate);
}

.feedback {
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
