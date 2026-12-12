<!-- RecallPanel（T-086）：焦点介入的「玩个小游戏」拉回面板——组装 MiniGame，
     数据源=focus 响应 game 字段（AI 已选题：question/options/answer_index，B19 无本地拼题、
     不调题库接口）。作答在前端比对 answer_index 得 correct → intervention 回执事件
     {intervention_id, correct, game_type}（白名单键）→ 服务端 resolved=1；不加经验/徽章。
     红线：不写学习状态（不碰 check_session/lp status）；answer_index 不入 behavior_event
     （meta 仅 intervention_id/correct/game_type）；回执与 dismiss 幂等（service 层守卫）。
     走时台化：检修摆位薄牌内的对局列——口径提示 .muted 刻线行；计时读数必须走 .read/.mono。 -->
<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import MiniGame from "../minigame/MiniGame.vue";
import type { GameAnswer, GameQuestion } from "../minigame/MiniGame.vue";
import EmptyState from "../common/EmptyState.vue";
import { useSessionStore } from "../../stores/session";
import { reportFocusGameDone, type FocusStoreLike } from "../../services/watchdog";

// 1 局 ≤60s（rule 4）；作答反馈短暂可见后自动收 overlay（rule 3）
const ROUND_TIMEOUT_MS = 60000;
const FEEDBACK_MS = 1200;
// 客户端组件接线键（不与服务端 meta 交互，回执不含 qid）；走 const 复用（对局两处同键）
const ROUND_QID = "focus-round";

const props = defineProps<{ overlay: FocusOverlayState }>();
const emit = defineEmits<{ done: [] }>();

const session = useSessionStore() as unknown as FocusStoreLike;

const payload = computed(() => props.overlay.game?.payload ?? null);
const questions = computed<GameQuestion[]>(() =>
  payload.value === null
    ? []
    : [
        {
          qid: ROUND_QID,
          stem: payload.value.question,
          options: payload.value.options,
        },
      ],
);

const answered = ref(false);
const feedback = ref<Record<string, GameAnswer>>({});
let roundTimer: ReturnType<typeof setTimeout> | null = null;
let feedbackTimer: ReturnType<typeof setTimeout> | null = null;

function closeRound(correct: boolean | null): void {
  reportFocusGameDone(session, props.overlay, correct);
  emit("done");
}

function onAnswer({ answer_index }: { qid: string; answer_index: number }): void {
  if (answered.value || payload.value === null) return; // 单题一局，只收一次
  answered.value = true;
  const correct = answer_index === payload.value.answer_index; // rule 2 前端比对
  feedback.value = { [ROUND_QID]: { index: answer_index, correct } };
  feedbackTimer = setTimeout(() => closeRound(correct), FEEDBACK_MS);
}

onMounted(() => {
  roundTimer = setTimeout(() => {
    if (!answered.value) closeRound(null); // 60s 超局：回执缺省 correct 键（仍 resolved=1）
  }, ROUND_TIMEOUT_MS);
});

onUnmounted(() => {
  if (roundTimer !== null) clearTimeout(roundTimer);
  if (feedbackTimer !== null) clearTimeout(feedbackTimer);
});
</script>

<template>
  <div class="recall-panel">
    <EmptyState
      v-if="payload === null"
      title="题目数据缺失"
      message="本次拉回未能加载小游戏，请先回到学习"
    />
    <template v-else>
      <p class="panel-tip muted">一题一局，答完就回到学习（不影响学习记录）</p>
      <MiniGame
        :game-type="props.overlay.game.game_type"
        :questions="questions"
        :answers="feedback"
        @answer="onAnswer"
      />
    </template>
  </div>
</template>

<style scoped>
/* 纸面作答卡内列：卡壳由 FocusOverlay 的介入卡（.k-card 纸面）提供，这里只列对局内容 */
.recall-panel {
  display: flex;
  flex-direction: column;
  gap: var(--s3);
  max-width: 420px;
}

/* 口径提示：mono 刻线行（muted 字面沿用全局 .muted） */
.panel-tip {
  margin: 0;
  padding-bottom: var(--s2);
  border-bottom: 1px solid var(--hairline);
  font-family: var(--mono);
  letter-spacing: 0.06em;
}
</style>
