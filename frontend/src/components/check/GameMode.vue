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
  <!-- 公会化：对局台——呢绒台面（velvet）上的纸面卡牌（MiniGame 内壳承担材质） -->
  <section class="game-mode velvet" aria-label="小游戏检验">
    <MiniGame
      :game-type="props.gameType"
      :questions="props.questions"
      :answers="props.answers"
      @answer="emit('answer', $event)"
    />
  </section>
</template>

<style scoped>
/* 呢绒台面布局：纸面卡牌（QuizFruit/MatchPair 材质各自承担）落在绿呢上；
   空态同样垫纸，保证墨字可读 */
.game-mode {
  padding: var(--s4) var(--s5);
  display: grid;
  gap: var(--s3);
  align-content: start;
}

.game-mode :deep(.empty-state) {
  background: var(--surface);
  border: 1px dashed var(--line);
  border-radius: var(--r-panel);
}
</style>
