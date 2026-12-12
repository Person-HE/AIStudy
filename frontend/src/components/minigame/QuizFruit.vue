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
/* 公会化：果签材质换皮——每题一张纸面题牌（呢绒台面上的纸卡），果签=次纸面圆签
   （金缘 hover、按下位金缘）；作答/计分逻辑不动 */
.fruit-questions {
  display: flex;
  flex-direction: column;
  gap: var(--s3);
  list-style: none;
  padding: 0;
  margin: 0;
}

.q-item {
  display: flex;
  flex-direction: column;
  gap: var(--s2);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-panel);
  padding: var(--s3) var(--s4);
}

.stem {
  margin: 0;
  font: 700 var(--fs-body) / 1.5 var(--display);
  color: var(--ink);
}

.fruits {
  display: flex;
  flex-wrap: wrap;
  gap: var(--s2);
  list-style: none;
  padding: 0;
  margin: 0;
}

.fruit {
  border: 1px solid var(--line);
  color: var(--ink);
  background: var(--surface-2);
  border-radius: var(--r-chip);
  padding: var(--s1) var(--s3);
  min-height: 36px;
  cursor: pointer;
  font: 600 var(--fs-small) / 1.2 var(--mono);
  transition: transform var(--t-fast) var(--ease-out), border-color var(--t-fast) var(--ease-soft),
    background-color var(--t-fast) var(--ease-soft), box-shadow var(--t-fast) var(--ease-soft);
}

.fruit:hover {
  transform: scale(1.05);
  border-color: var(--accent-deep);
}

.fruit:active {
  transform: scale(0.96);
}

/* 按下位：金缘纸面 */
.fruit[aria-pressed="true"] {
  background: var(--surface);
  border-color: var(--accent-deep);
  box-shadow: 0 0 0 1px var(--accent-deep);
}

/* 对错反馈：纸签条（形状+文字双编码，呢绒/纸面均可读） */
.feedback {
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
