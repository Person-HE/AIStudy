<script setup lang="ts">
// 检验页 /check/:lpId（T-056；frontend-design §2/§3.6、business-flows §6.1、interaction-spec §6）。
// 布局：顶栏=小点标题+ModeShell（mode chip/结束/中止）｜主区=四模式视图｜
// 结果=ResultPanel｜续入=#25 确认面（rule 4）。状态机在 services/check.ts。
// **严禁 GET lesson（首次访问会把未学→学习中，副作用）**；检验内容不落 localStorage（B19）。
// UX-002（已批准案单）：无 lpId → EmptyState 三合一（标题+说明+「去计划」主钮）；
// 骨架条只留给「lpId 存在但数据加载中」的真实场景。
// 主提交（COMP-03）：对话检终局「到这里，出结果」与 ModeShell「结束检验」均为锤击确认件——
// 按住蓄力松手才 completeCheck，误触物理切断（05-设计文档 §8）。
import { computed, onBeforeUnmount, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";
import AsyncPlaceholder from "../components/common/AsyncPlaceholder.vue";
import ModeShell from "../components/check/ModeShell.vue";
import QuizMode from "../components/check/QuizMode.vue";
import SocraticMode from "../components/check/SocraticMode.vue";
import FeynmanMode from "../components/check/FeynmanMode.vue";
import GameMode from "../components/check/GameMode.vue";
import ResultPanel from "../components/check/ResultPanel.vue";
import EmptyState from "../components/common/EmptyState.vue";
import StrikeButton from "../components/common/StrikeButton.vue";
import { createCheckFlow, type CheckMode } from "../services/check";
import { useSessionStore } from "../stores/session";

const route = useRoute();
const router = useRouter();
const session = useSessionStore();
const flow = createCheckFlow();
const state = flow.state;

// 无 lpId（UX-002）：从今日清单挑一块料的空态（判定在模板分流）
const noLp = computed(() => {
  const lp = Number(route.params.lpId);
  return !(Number.isFinite(lp) && lp > 0);
});

onMounted(async () => {
  const lpId = Number(route.params.lpId);
  if (Number.isFinite(lpId) && lpId > 0) {
    await flow.enter(lpId);
  }
});

onBeforeUnmount(() => flow.close());

const offline = computed(() => session.offline);

async function onModeChange(mode: string): Promise<void> {
  await flow.switchMode(mode as CheckMode);
}

async function onAbort(): Promise<void> {
  flow.requestAbortConfirm(true);
}

async function onAbortConfirmed(): Promise<void> {
  const ok = await flow.abort();
  if (ok) router.push({ name: "plan" }); // 回待检并退出（验收 2）
}

function onEnd(): void {
  void flow.completeCheck();
}

function onAnswer(payload: { qid: string; answer_index: number }): void {
  void flow.submitAnswer(payload.qid, payload.answer_index);
}

function onRelearn(): void {
  router.push({ name: "learn", params: { lpId: String(state.lpId) } }); // 未中回流 CTA（验收 3）
}

function onRecheck(): void {
  void flow.enter(state.lpId);
}
</script>

<template>
  <div class="check-page">
    <!-- UX-002：未选点位 → 三合一空态（骨架条不在此态出现） -->
    <EmptyState
      v-if="noLp"
      title="先选一块要检验的料"
      hint="检验一次 = 锤一次——从今日清单挑一个学过的点位"
      data-testid="check-empty"
    >
      <RouterLink class="k-btn primary" to="/plan">去计划</RouterLink>
    </EmptyState>

    <AsyncPlaceholder v-else-if="state.phase === 'loading'" variant="text" status="running" />

    <div v-else-if="state.phase === 'error'" class="err" role="alert">
      {{ state.error }}
      <button class="k-btn secondary" :disabled="offline" @click="flow.enter(state.lpId)">重试</button>
    </div>

    <!-- rule 4：#25 确认续入进行中会话（同一 check_id） -->
    <div v-else-if="state.phase === 'rival'" class="rival k-card">
      <p class="rival-head">有一次检验还没完成</p>
      <p class="rival-sub">检验编号 #{{ state.rivalId }}：同一时间只保留一次检验。</p>
      <div class="rival-actions">
        <button class="k-btn primary" :disabled="offline" @click="flow.resume()">继续检验</button>
        <button class="k-btn secondary" type="button" @click="router.push({ name: 'plan' })">回今日清单</button>
      </div>
    </div>

    <template v-else-if="state.phase === 'session' && state.session">
      <header class="head">
        <h2 class="title">检验进行中</h2>
      </header>
      <ModeShell
        :mode="state.session.mode"
        :mode-source="state.session.mode_source"
        :busy="state.busy"
        :completing="state.completing"
        :offline="offline"
        @mode-change="onModeChange"
        @abort-request="onAbort"
        @end-request="onEnd"
      />

      <p v-if="offline" class="off" role="alert">离线中：检验不可用，本地已学内容仍可查看</p>
      <p v-if="state.resumeInfo" class="resume-hint k-card">
        已回到进行中的检验（#{{ state.session?.check_id }}）。对话检可继续作答；客观题题面不在续入面里，可在上方切换模式重出题面，或直接结束检验出结果。
      </p>

      <!-- abort 确认（T-055；页面在确认后才调用 flow.abort） -->
      <div v-if="state.abortConfirm" class="abort-confirm k-card" role="alertdialog" aria-label="中止确认">
        <p>中止后本次检验作废，小点回到待检。</p>
        <div class="rival-actions">
          <button class="k-btn danger" data-confirm="true" :disabled="state.aborting" @click="onAbortConfirmed">确认中止</button>
          <button class="k-btn secondary" type="button" @click="flow.requestAbortConfirm(false)">继续检验</button>
        </div>
      </div>

      <!-- 四模式视图（mode 与 response 一致） -->
      <QuizMode
        v-if="state.session.mode === 'quiz'"
        :questions="state.session.content.questions ?? []"
        :answers="state.answers"
        :answering-qid="state.answeringQid"
        :offline="offline"
        @answer="onAnswer"
      />
      <SocraticMode
        v-else-if="state.session.mode === 'socratic'"
        :messages="state.msgs"
        :streaming="state.streaming"
        :busy="state.busy"
        :error="state.chatError"
        :disabled="offline"
        :signals="state.lastSignals"
        :on-send="(t: string) => flow.sendTurn(t)"
        @retry="flow.retryTurn"
      />
      <FeynmanMode
        v-else-if="state.session.mode === 'feynman'"
        :messages="state.msgs"
        :streaming="state.streaming"
        :busy="state.busy"
        :error="state.chatError"
        :disabled="offline"
        :signals="state.lastSignals"
        :on-send="(t: string) => flow.sendTurn(t)"
        @retry="flow.retryTurn"
      />
      <GameMode
        v-else-if="state.session.mode === 'game'"
        :game-type="state.session.content.game_type"
        :questions="state.session.content.questions ?? []"
        :answers="state.answers"
        :offline="offline"
        @answer="onAnswer"
      />

      <!-- 对话检终局：输入框外的显式收口（complete 可带 final_answer）——锤击确认件 -->
      <div
        v-if="state.session.mode === 'socratic' || state.session.mode === 'feynman'"
        class="end-wrap"
      >
        <StrikeButton
          label="到这里，出结果"
          hint="按住蓄力到环满后松手出结果；键盘按住空格 ≥300ms 松手等效"
          :disabled="state.busy || state.completing || offline"
          @strike="onEnd"
        />
      </div>
      <p v-if="state.chatError && state.session.mode === 'quiz' || state.session.mode === 'game'" class="err line" role="alert">
        {{ state.chatError.message }}
      </p>
    </template>

    <div v-else-if="state.phase === 'aborted'" class="rival k-card">
      <p class="rival-head">已中止</p>
      <p class="rival-sub">小点已回到待检，可稍后再检。</p>
      <button class="k-btn secondary" type="button" @click="router.push({ name: 'plan' })">回今日清单</button>
    </div>

    <ResultPanel
      v-else-if="state.phase === 'done' && state.completed"
      :completed="state.completed"
      :lp-id="state.lpId"
      @relearn="onRelearn"
      @recheck="onRecheck"
    />
  </div>
</template>

<style scoped>
.check-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.head .title {
  margin: 0;
  font-size: 18px;
}
.err {
  padding: 12px;
  background: color-mix(in oklch, var(--rust) 7%, var(--surface-paper));
  border: 1px solid color-mix(in oklch, var(--rust) 45%, var(--surface-paper));
  color: var(--rust);
  border-radius: var(--radius-worn);
  display: flex;
  gap: 10px;
  align-items: center;
  justify-content: space-between;
}
.rival,
.abort-confirm {
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.rival-head {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
}
.rival-sub {
  margin: 0;
  font-size: 13px;
  color: var(--text-secondary);
}
.rival-actions {
  display: flex;
  gap: 8px;
}
.off {
  margin: 0;
  padding: 10px 12px;
  background: color-mix(in oklch, var(--ember-deep) 8%, var(--surface-paper));
  border: 1px solid color-mix(in oklch, var(--ember-deep) 35%, var(--surface-paper));
  color: var(--ember-deep);
  border-radius: var(--radius-worn);
  font-size: 13px;
}
.end-wrap {
  display: flex;
  justify-content: flex-start;
}
</style>
