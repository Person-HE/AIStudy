<script setup lang="ts">
// 诊断页 /diagnose（T-027；frontend-design §3.2、interaction-spec §2）。
// 布局：左=对话流（SSE 流式气泡），右=目标输入卡+进度（对话评估→测试题→结果）。
// 状态机 idle→chatting→test→done 在 services/diagnosis.ts（逻辑/视图分离，T-012 同口径）。
import { computed, onBeforeUnmount, ref } from "vue";
import { useRouter } from "vue-router";
import ChatBubble from "../components/diagnosis/ChatBubble.vue";
import QuestionCard from "../components/diagnosis/QuestionCard.vue";
import EmptyState from "../components/common/EmptyState.vue";
import { createDiagnosisFlow } from "../services/diagnosis";
import { useSessionStore } from "../stores/session";

const router = useRouter();
const session = useSessionStore();
const flow = createDiagnosisFlow();
const state = flow.state;

const goalText = ref("");
const turnText = ref("");

const STEPS = [
  { key: "chatting", label: "对话评估" },
  { key: "test", label: "测试题" },
  { key: "done", label: "结果" },
] as const;

const stepIndex = computed(() => STEPS.findIndex((s) => s.key === state.stage));

async function onStart() {
  if (session.offline) return; // 规则 5：离线禁用发起
  const ok = await flow.start(goalText.value);
  if (ok) goalText.value = "";
  // T-012 口径：AI 降级位由各域置位，ErrorBanner 消费
  if (!ok && state.lastErrorCode === "AI_UNAVAILABLE") session.aiDegraded = true;
}

function onSendTurn() {
  flow.sendTurn(turnText.value);
  turnText.value = "";
}

async function onSubmitTest() {
  await flow.submitTest();
}

// 规则 3：done 页 CTA「生成我的计划」→ /plan，goal 创建表单预填 diagnostic_id（T-028 消费）
function goPlan() {
  if (!state.result) return;
  router.push({ name: "plan", query: { diagnostic_id: String(state.result.diagnostic_id) } });
}

onBeforeUnmount(() => flow.close());
</script>

<template>
  <!-- 定 · 工坊：非对称 1fr/320px（诊断书主块 + 执事侧台），≤900 单列重排 -->
  <div class="diagnose-page">
    <!-- 左：问诊对话流（诊断书羊皮纸面） -->
    <section class="chat-col panel" aria-label="问诊对话">
      <header class="col-head">
        <h2 class="chat-title">诊断书 · 问诊录</h2>
        <p class="col-mark label">执事对谈 · 逐字记录</p>
      </header>

      <template v-if="state.stage === 'idle'">
        <EmptyState title="说说你想学什么，AI 会先聊聊你的基础" />
      </template>

      <template v-else-if="state.stage === 'done' && state.result">
        <!-- 规则 3：结果页（执事判定：等级评估大字+分数+建议+CTA） -->
        <div class="result-panel">
          <p class="result-kicker label">执事判定</p>
          <p class="assess">{{ state.result.level_assess }}</p>
          <p class="score num">评估分 {{ state.result.score }}</p>
          <p class="advice">{{ state.result.advice }}</p>
          <button class="btn btn-primary go-plan" @click="goPlan">生成我的计划</button>
        </div>
      </template>

      <template v-else-if="state.stage === 'test'">
        <p class="sub-title">完成下面的小题（≤10 题）</p>
        <QuestionCard
          v-for="item in state.test"
          :key="item.qid"
          :item="item"
          :answer="state.answers[item.qid]"
          @select="flow.setAnswer"
        />
        <button
          class="btn btn-primary submit-test"
          :disabled="!flow.allAnswered()"
          @click="onSubmitTest"
        >
          提交答案
        </button>
      </template>

      <template v-else>
        <!-- chatting：执事对话流 + SSE error 空态+重试（规则 4，沿用同一 session_id） -->
        <div class="chat-flow" aria-live="polite">
          <ChatBubble v-for="(m, i) in state.messages" :key="i" :role="m.role" :text="m.text" />
          <ChatBubble
            v-if="state.busy && state.streaming"
            role="ai"
            :text="state.streaming"
            streaming
          />
          <EmptyState v-if="state.sseError" title="AI 回复中断，可重试">
            <button class="btn btn-ghost retry-btn" @click="flow.retryTurn">重试</button>
          </EmptyState>
        </div>
        <div class="turn-input">
          <textarea
            v-model="turnText"
            class="input"
            rows="2"
            placeholder="说说你的情况"
            :disabled="state.busy"
            @keydown.enter.exact.prevent="onSendTurn"
          ></textarea>
          <button
            class="btn send-btn"
            :disabled="state.busy || !turnText.trim()"
            @click="onSendTurn"
          >
            发送
          </button>
        </div>
      </template>
    </section>

    <aside class="side-col">
      <!-- 右：目标输入卡（委托申请）+ 进度（回合计） -->
      <div class="goal-card panel">
        <p class="col-title label">学习目标</p>
        <textarea
          v-model="goalText"
          class="input"
          rows="3"
          placeholder="用大白话说说你想学什么"
          :disabled="session.offline || state.stage !== 'idle'"
          maxlength="1000"
        ></textarea>
        <p v-if="state.formError" class="form-error">{{ state.formError }}</p>
        <button class="btn btn-primary start-btn" :disabled="session.offline" @click="onStart">
          开始诊断
        </button>
      </div>
      <div class="progress-card panel">
        <p class="col-title label">进度</p>
        <ol class="steps">
          <li
            v-for="(s, i) in STEPS"
            :key="s.key"
            :class="{ active: i === stepIndex, past: i < stepIndex }"
          >
            <span class="step-dot" aria-hidden="true"></span>
            <span class="step-label">{{ s.label }}</span>
          </li>
        </ol>
      </div>
    </aside>
  </div>
</template>

<style scoped>
/* ---------- 布局：非对称 1fr/320px ---------- */
.diagnose-page {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  gap: var(--s5);
  align-items: start;
}

/* ---------- 左：诊断书主块（.panel 羊皮纸三层阴影） ---------- */
.chat-col {
  display: flex;
  flex-direction: column;
  gap: var(--s3);
  min-height: 360px;
}

.col-head {
  border-bottom: 1px solid var(--hairline);
  padding-bottom: var(--s2);
  display: grid;
  gap: 2px;
}

.chat-title {
  font: 700 var(--fs-body) / 1.4 var(--display);
}

/* ---------- 结果：执事判定（verdict 刻线） ---------- */
.result-panel {
  display: grid;
  gap: var(--s2);
  border-top: 2px solid var(--ink);
  padding-top: var(--s3);
}

.assess {
  font: 900 clamp(24px, 2.6vw, 34px) / 1.25 var(--display);
  letter-spacing: -0.01em;
  color: var(--guild);
}

.score {
  font-size: var(--fs-small);
  color: var(--accent-deep);
}

.advice {
  font-size: var(--fs-body);
  line-height: 1.7;
  max-width: 60ch;
}

.go-plan {
  justify-self: start;
  margin-top: var(--s2);
}

/* ---------- 测试题阶段 ---------- */
.sub-title {
  font: 700 var(--fs-body) / 1.4 var(--display);
}

.submit-test {
  align-self: flex-end;
}

/* ---------- 对话流 + 回合输入 ---------- */
.chat-flow {
  display: flex;
  flex-direction: column;
  gap: var(--s3);
  flex: 1;
}

.turn-input {
  display: flex;
  gap: var(--s2);
  align-items: flex-end;
}

.turn-input textarea {
  flex: 1;
  resize: vertical;
}

/* ---------- 右：侧台 ---------- */
.side-col {
  display: grid;
  gap: var(--s4);
}

.goal-card,
.progress-card {
  display: flex;
  flex-direction: column;
  gap: var(--s2);
}

.goal-card textarea {
  resize: vertical;
}

.start-btn {
  justify-content: center;
  margin-top: var(--s1);
}

/* 进度：回合刻（图例点 + mono 回合名） */
.steps {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: var(--s2);
  font: 500 var(--fs-small) / 1.4 var(--mono);
  letter-spacing: 0.06em;
  color: var(--muted);
}

.steps li {
  display: flex;
  align-items: center;
  gap: var(--s2);
}

.step-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  border: 2px solid var(--hairline);
  flex: 0 0 auto;
}

.steps .active {
  color: var(--ink);
  font-weight: 700;
}

.steps .active .step-dot {
  background: var(--accent);
  border-color: var(--accent-deep);
}

.steps .past {
  color: var(--ok);
}

.steps .past .step-dot {
  background: var(--ok);
  border-color: var(--ok);
}

/* ---------- ≤900 单列重排 ---------- */
@media (max-width: 900px) {
  .diagnose-page {
    grid-template-columns: 1fr;
    gap: var(--s4);
  }
}
</style>
