<script setup lang="ts">
// GameMode（T-056 rule 1）：MiniGame 组件（T-057）组装——game_type=quiz_fruit/match
// 由 content.game_type 决定；作答事件 → POST answers（通过 emit('answer') 上抛检 flow）。
// 走时台化：对局台（MiniGame 内壳承担视觉）；本壳只负责 game_mode 边界。
import MiniGame from "../minigame/MiniGame.vue";
import type { CheckQuestion, AnswerMark } from "./QuizMode.vue";

const props = defineProps<{
  gameType?: string;
  questions: CheckQuestion[];
  answers?: Record<string, AnswerMark>;
  offline?: boolean;
}>();

const emit = defineEmits<{ (e: "answer", payload: { qid: string; answer_index: number }): void }>();
</script>

<template>
  <section class="game-mode k-card" aria-label="小游戏检验">
    <MiniGame
      :game-type="props.gameType"
      :questions="props.questions"
      :answers="props.answers"
      @answer="emit('answer', $event)"
    />
  </section>
</template>

<style scoped>
.game-mode {
  padding: var(--space-3) var(--space-4);
}
</style>
