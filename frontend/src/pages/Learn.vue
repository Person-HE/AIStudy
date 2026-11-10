<script setup lang="ts">
// 学习页 /learn/:lpId（T-046；frontend-design §3.5、frontend §2、interaction-spec §5；**非 /lesson/{lpId}**）。
// 布局：顶部=小点标题+估时读数+状态签条｜主区=影像画卡×2+四模式静场课件｜
// 右侧栏=AI 答疑面板（SSEChat 组装）｜底栏=LearnDoneBar（COMP-03 落锤提交）。
// 状态机在 services/learn.ts（逻辑/视图分离，diagnosis/plans 同口径）。
// UX-001（已批准案单）：无 lpId 且无续学位 → EmptyState 三合一（标题+说明+「去计划」主钮），
// 不再整页空白（rules 六则之六）。整页按「静场课程板」呈现：正文区零装饰、状态改由字面量签条表达。
import { computed, onBeforeUnmount, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";
import SSEChat from "../components/common/SSEChat.vue";
import AsyncPlaceholder from "../components/common/AsyncPlaceholder.vue";
import ContentBlock from "../components/lesson/ContentBlock.vue";
import MediaCard from "../components/lesson/MediaCard.vue";
import LearnDoneBar from "../components/lesson/LearnDoneBar.vue";
import EmptyState from "../components/common/EmptyState.vue";
import { createLearnFlow } from "../services/learn";
import { useSessionStore } from "../stores/session";

const route = useRoute();
const router = useRouter();
const session = useSessionStore();
const flow = createLearnFlow();
const state = flow.state;

// 无 lpId 且无续学位（UX-001）：空态判定（模板不用全局 localStorage——取值在 script 完成）
const hasLp = computed(() => {
  const lp = Number(route.params.lpId);
  if (Number.isFinite(lp) && lp > 0) return true;
  const last = typeof localStorage !== "undefined" ? localStorage.getItem("last_lp_id") : null;
  return !!(last && Number.isFinite(Number(last)) && Number(last) > 0);
});

onMounted(async () => {
  const lpId = Number(route.params.lpId);
  if (Number.isFinite(lpId) && lpId > 0) {
    await flow.enter(lpId);
  } else {
    // 无 lpId（恢复位）：localStorage last_lp_id → 有则续学，无则空态
    const last = localStorage.getItem("last_lp_id");
    if (last && Number.isFinite(Number(last)) && Number(last) > 0) {
      await flow.enter(Number(last));
    }
  }
});

// 状态签条档位（纯展示换皮：字面量 → chip 变体；文案仍以后端字面量为真源）
const lpChip = computed(() => {
  const s = state.lesson?.lp.status ?? "";
  if (s === "学习中") return "chip is-doing";
  if (s === "待检" || s === "需复习") return "chip is-await";
  return "chip";
});

async function onDone() {
  const next = await flow.completeAndNext();
  if (next !== null) {
    router.push({ name: "learn", params: { lpId: String(next) } });
  } else {
    router.push({ name: "plan" }); // 今日已无未掌握小点 → 回今日清单
  }
}

function startVideo() {
  void flow.startMedia("video");
}
function startAnimation() {
  void flow.startMedia("animation");
}

onBeforeUnmount(() => flow.closeQA());
</script>

<template>
  <div class="learn-page">
    <!-- UX-001：未选点位（无 lpId 且无续学位且不在加载/错误/课件态）→ 三合一空态 -->
    <EmptyState
      v-if="!hasLp && !state.loading && !state.lesson && !state.lessonError"
      title="这摆还没上弦"
      hint="先做一次水平诊断，或从今日计划里挑一个点位开始"
      data-testid="learn-empty"
    >
      <RouterLink class="k-btn primary" to="/plan">去计划</RouterLink>
    </EmptyState>

    <template v-else>
      <AsyncPlaceholder
        v-if="state.loading"
        variant="text"
        status="running"
      />

      <div v-else-if="state.lessonError" class="err banner is-error" role="alert">
        {{ state.lessonError }}
      </div>

      <template v-else-if="state.lesson">
        <!-- 顶部：小点标题 + 状态签条 + 估时读数 -->
        <header class="head k-card">
          <h2 class="title block-title">{{ state.lesson.lp.title }}</h2>
          <span :class="lpChip">{{ state.lesson.lp.status }}</span>
          <span class="est read">{{ state.lesson.lp.est_minutes }}min 估时</span>
        </header>

        <div class="body">
          <!-- 主区：媒体卡 + 课件 -->
          <main class="main">
            <MediaCard
              v-for="mt in (['video', 'animation'] as const)"
              :key="mt"
              :media-type="mt"
              :block="state.lesson[mt]"
              @sample="flow.addSampledSeconds"
              @retry="mt === 'video' ? startVideo() : startAnimation()"
            />

            <!-- 原文区：pending → 占位（轮询由流层承接）；ready → 四模式；failed → 重试 -->
            <template v-if="state.lesson.text.status === 'pending'">
              <AsyncPlaceholder variant="text" status="pending" />
              <button class="k-btn retry-text" :disabled="session.offline" @click="flow.retryText">
                原文迟迟未好? 重新生成
              </button>
            </template>
            <div v-else-if="state.lesson.text.status === 'failed'" class="text-failed banner is-error">
              <p>原文生成失败，可重试；不影响其他学习</p>
              <button class="k-btn" :disabled="session.offline" @click="flow.retryText">重试</button>
            </div>
            <ContentBlock
              v-else-if="state.lesson.text.status === 'ready'"
              :content="state.content"
              :plain="state.lesson.original_text ?? ''"
              status="ready"
            />
          </main>

          <!-- 右侧栏：AI 答疑面板（SSEChat 组装） -->
          <aside class="qa-col">
            <button class="k-btn qa-toggle" :disabled="session.offline" @click="flow.toggleQA()">
              {{ state.qaOpen ? "收起答疑" : "有疑问" }}
            </button>
            <div v-if="state.qaOpen" class="qa-panel k-card">
              <SSEChat
                :messages="[
                  ...state.qaMessages.map((m) => ({ role: m.role, text: m.text, streaming: m.streaming })),
                  ...(state.qaBusy && state.qaStreaming
                    ? [{ role: 'ai' as const, text: state.qaStreaming, streaming: true }]
                    : []),
                ]"
                :sending="state.qaBusy"
                :error="state.qaError"
                :disabled="session.offline"
                :on-send="flow.ask"
                @retry="flow.retryQA"
              />
              <p v-if="session.offline" class="qa-off">离线中：答疑暂不可用</p>
            </div>
          </aside>
        </div>

        <!-- 底栏：学完了（study_seconds 采样喂入；complete 失败 → error 态重试） -->
        <LearnDoneBar
          :lp-status="state.lesson.lp.status"
          :completing="state.completing"
          :study-seconds="state.studySeconds"
          :est-minutes="state.lesson.lp.est_minutes"
          :offline="session.offline"
          :error="state.completeError !== ''"
          @complete="onDone"
        />
      </template>

      <!-- 无 lpId 但 last_lp_id 存在而 enter 失败/无 lesson：错误条兜底（不再裸白屏） -->
      <div
        v-else-if="!state.loading"
        class="err banner is-error err-row"
        role="alert"
      >
        <span>课件没能载入，稍后再试</span>
        <RouterLink class="k-btn" to="/plan">去计划</RouterLink>
      </div>
    </template>
  </div>
</template>

<style scoped>
.learn-page {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

/* 顶部铭牌：标题 + 状态签条 + 估时读数 */
.head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2) var(--space-3);
  padding: var(--space-3) var(--space-4);
}

.title {
  margin-right: var(--space-1);
}

.est {
  font-size: var(--text-xs);
}

/* 两列工位：静场课程板 + 答疑栏 */
.body {
  display: flex;
  gap: var(--space-4);
  align-items: flex-start;
}

.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  /* 静场 课程板：正文区不做 hover 装饰扩张，状态由字面量签条与刻线表达 */
}

.retry-text {
  align-self: flex-start;
}

.text-failed {
  align-items: center;
}

.text-failed p {
  margin: 0;
}

.qa-col {
  width: 300px;
  flex: none;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.qa-panel {
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.qa-off {
  margin: 0;
  padding-top: var(--space-2);
  border-top: 1px solid var(--c-hairline);
  font-size: var(--text-xs);
  color: var(--c-ink-2);
}

.err {
  /* banner.is-error 提供门色；此处只调首行内距对位 */
  margin-bottom: 0;
}

.err-row {
  justify-content: space-between;
}

/* ≤768 单列自适应 */
@media (max-width: 768px) {
  .body {
    flex-direction: column;
  }

  .qa-col {
    width: 100%;
  }
}
</style>
