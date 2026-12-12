<script setup lang="ts">
// MiniGame（T-057 rule 1）：game/match 模式微游戏外壳——game_type 按开检 content.game_type
// 分派实现（quiz_fruit→QuizFruit / match→MatchPair）；组件自身不发网，
// 作答事件逐层上抛（GameMode→check flow→POST answers）。监测复用件（T-086 同协议）。
// 走时台化：对局匣——未知类型给中性检修单文案（零数值激励——红线）。
import QuizFruit from "./QuizFruit.vue";
import MatchPair from "./MatchPair.vue";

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
  gameType?: string;
  questions: GameQuestion[];
  answers?: Record<string, GameAnswer>;
}>();

const emit = defineEmits<{ (e: "answer", payload: { qid: string; answer_index: number }): void }>();
</script>

<template>
  <QuizFruit
    v-if="props.gameType === 'quiz_fruit'"
    :questions="props.questions"
    :answers="props.answers"
    @answer="emit('answer', $event)"
  />
  <MatchPair
    v-else-if="props.gameType === 'match'"
    :questions="props.questions"
    :answers="props.answers"
    @answer="emit('answer', $event)"
  />
  <p v-else class="bad-type" role="alert">游戏模式未被识别</p>
</template>

<style scoped>
/* 公会化：未知类型=蜡封缘检修签条（中性 alert，零数值） */
.bad-type {
  margin: 0;
  align-self: flex-start;
  font: 500 var(--fs-label) / 1.8 var(--mono);
  padding: 0 var(--s2);
  border: 1px solid rgba(162, 38, 31, 0.45);
  border-radius: var(--r-chip);
  background: var(--surface);
  color: var(--danger);
}
</style>
