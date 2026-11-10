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
  <div class="diagnose-page">
    <section class="chat-col k-card">
      <!-- 左：对话流 -->
      <template v-if="state.stage === 'idle'">
        <EmptyState title="说说你想学什么，AI 会先聊聊你的基础" />
      </template>

      <template v-else-if="state.stage === 'done' && state.result">
        <!-- 规则 3：结果页（等级评估大字+分数+建议+CTA） -->
        <div class="result-panel">
          <p class="assess">{{ state.result.level_assess }}</p>
          <p class="score">评估分 {{ state.result.score }}</p>
          <p class="advice">{{ state.result.advice }}</p>
          <button class="cta" @click="goPlan">生成我的计划</button>
        </div>
      </template>

      <template v-else-if="state.stage === 'test'">
        <p class="col-title">完成下面的小题（≤10 题）</p>
        <QuestionCard
          v-for="item in state.test"
          :key="item.qid"
          :item="item"
          :answer="state.answers[item.qid]"
          @select="flow.setAnswer"
        />
        <button class="cta submit-test" :disabled="!flow.allAnswered()" @click="onSubmitTest">
          提交答案
        </button>
      </template>

      <template v-else>
        <!-- chatting：气泡流 + SSE error 空态+重试（规则 4，沿用同一 session_id） -->
        <div class="chat-flow">
          <ChatBubble v-for="(m, i) in state.messages" :key="i" :role="m.role" :text="m.text" />
          <ChatBubble
            v-if="state.busy && state.streaming"
            role="ai"
            :text="state.streaming"
            streaming
          />
          <EmptyState v-if="state.sseError" title="AI 回复中断，可重试">
            <button class="cta" @click="flow.retryTurn">重试</button>
          </EmptyState>
        </div>
        <div class="turn-input">
          <textarea
            v-model="turnText"
            rows="2"
            placeholder="说说你的情况"
            :disabled="state.busy"
            @keydown.enter.exact.prevent="onSendTurn"
          ></textarea>
          <button class="cta" :disabled="state.busy || !turnText.trim()" @click="onSendTurn">
            发送
          </button>
        </div>
      </template>
    </section>

    <aside class="side-col">
      <!-- 右：目标输入卡 + 进度 -->
      <div class="goal-card k-card">
        <p class="col-title">学习目标</p>
        <textarea
          v-model="goalText"
          rows="3"
          placeholder="用大白话说说你想学什么"
          :disabled="session.offline || state.stage !== 'idle'"
          maxlength="1000"
        ></textarea>
        <p v-if="state.formError" class="form-error">{{ state.formError }}</p>
        <button class="cta start-btn" :disabled="session.offline" @click="onStart">
          开始诊断
        </button>
      </div>
      <div class="progress-card k-card">
        <p class="col-title">进度</p>
        <ol class="steps">
          <li
            v-for="(s, i) in STEPS"
            :key="s.key"
            :class="{ active: i === stepIndex, past: i < stepIndex }"
          >
            {{ s.label }}
          </li>
        </ol>
      </div>
    </aside>
  </div>
</template>

<style scoped>
.diagnose-page {
  display: flex;
  gap: var(--space-4);
  align-items: flex-start;
}
.chat-col {
  flex: 1;
  min-height: 360px;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: var(--space-4) var(--space-6);
}
.side-col {
  width: 280px;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.goal-card,
.progress-card {
  padding: var(--space-4) var(--space-6);
}
.col-title {
  font-weight: 600;
  margin: 0 0 var(--space-2);
}
.chat-flow {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  flex: 1;
}
.turn-input {
  display: flex;
  gap: var(--space-2);
  align-items: flex-end;
}
.turn-input textarea,
.goal-card textarea {
  flex: 1;
  border: 1px solid var(--c-hairline);
  border-radius: var(--radius-plate);
  background: var(--c-surface);
  color: var(--c-ink);
  padding: var(--space-2);
  font: inherit;
  resize: vertical;
}
.cta {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  background: var(--c-primary);
  color: var(--c-surface);
  border: 1px solid var(--c-primary);
  border-radius: var(--radius-plate);
  padding: var(--space-2) var(--space-4);
  font-size: var(--text-sm);
  cursor: pointer;
}
.cta:hover:not([disabled]) {
  background: var(--c-brass-deep);
  border-color: var(--c-brass-deep);
}
.cta:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.form-error {
  color: var(--c-danger);
  font-size: var(--text-xs);
  margin: var(--space-2) 0 0;
}
.result-panel {
  text-align: center;
  padding: var(--space-8) 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  align-items: center;
}
.assess {
  font-size: var(--text-xl);
  font-weight: 700;
  color: var(--c-primary);
  margin: 0;
}
.steps {
  margin: 0;
  padding-left: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  font-size: var(--text-xs);
  color: var(--c-ink-2);
}
.steps .active {
  color: var(--c-primary);
  font-weight: 600;
}
.steps .past {
  color: var(--c-ok);
}
.submit-test {
  align-self: flex-end;
}
</style>
