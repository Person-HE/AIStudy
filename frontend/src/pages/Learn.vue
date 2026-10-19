<script setup lang="ts">
// 学习页 /learn/:lpId（T-046；frontend-design §3.5、frontend §2、interaction-spec §5；**非 /lesson/{lpId}**）。
// 布局：顶部=小点标题+估时+状态 chip｜主区=媒体卡（video/animation）+四模式课件｜
// 右侧栏=AI 答疑面板（SSEChat 组装）｜底栏=LearnDoneBar。
// 状态机在 services/learn.ts（逻辑/视图分离，diagnosis/plans 同口径）。
import { onBeforeUnmount, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";
import SSEChat from "../components/common/SSEChat.vue";
import AsyncPlaceholder from "../components/common/AsyncPlaceholder.vue";
import ContentBlock from "../components/lesson/ContentBlock.vue";
import MediaCard from "../components/lesson/MediaCard.vue";
import LearnDoneBar from "../components/lesson/LearnDoneBar.vue";
import { createLearnFlow } from "../services/learn";
import { useSessionStore } from "../stores/session";

const route = useRoute();
const router = useRouter();
const session = useSessionStore();
const flow = createLearnFlow();
const state = flow.state;

onMounted(async () => {
  const lpId = Number(route.params.lpId);
  if (Number.isFinite(lpId) && lpId > 0) {
    await flow.enter(lpId);
  } else {
    // 无 ：lpId（恢复位）：localStorage last_lp_id → 有则续学，无则空态
    const last = localStorage.getItem("last_lp_id");
    if (last && Number.isFinite(Number(last)) && Number(last) > 0) {
      await flow.enter(Number(last));
    }
  }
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
    <AsyncPlaceholder
      v-if="state.loading"
      variant="text"
      status="running"
    />

    <div v-else-if="state.lessonError" class="err" role="alert">
      {{ state.lessonError }}
    </div>

    <template v-else-if="state.lesson">
      <!-- 顶部：小点标题+估时+状态 chip -->
      <header class="head k-card">
        <h2 class="title">{{ state.lesson.lp.title }}</h2>
        <span class="chip">{{ state.lesson.lp.status }}</span>
        <span class="est">{{ state.lesson.lp.est_minutes }}min 估时</span>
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
            <button class="cta retry-text" :disabled="session.offline" @click="flow.retryText">
              原文迟迟未好? 重新生成
            </button>
          </template>
          <div v-else-if="state.lesson.text.status === 'failed'" class="text-failed">
            <p>原文生成失败，可重试；不影响其他学习</p>
            <button class="cta" :disabled="session.offline" @click="flow.retryText">重试</button>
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
          <button class="cta qa-toggle" :disabled="session.offline" @click="flow.toggleQA()">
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

      <!-- 底栏：学完了（study_seconds 采样喂入） -->
      <LearnDoneBar
        :lp-status="state.lesson.lp.status"
        :completing="state.completing"
        :study-seconds="state.studySeconds"
        :est-minutes="state.lesson.lp.est_minutes"
        :offline="session.offline"
        @complete="onDone"
      />
    </template>
  </div>
</template>

<style scoped>
.learn-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.head {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
}
.title {
  margin: 0;
  font-size: 18px;
}
.chip {
  background: var(--color-badge, #e6f4ff);
  color: var(--color-primary, #1677ff);
  border-radius: 10px;
  padding: 2px 10px;
  font-size: 12px;
}
.est {
  font-size: 12px;
  color: #666;
}
.body {
  display: flex;
  gap: 16px;
  align-items: flex-start;
}
.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.main :deep(.media-card),
.main :deep(.content) {
  background: var(--color-bg, #fff);
}
.text-failed {
  padding: 12px;
  background: #fff7e6;
  border: 1px solid var(--color-badge);
  border-radius: 8px;
  font-size: 13px;
  color: #874d00;
}
.retry-text {
  align-self: flex-start;
}
.qa-col {
  width: 300px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.qa-panel {
  padding: 12px;
}
.qa-off {
  margin: 8px 0 0;
  font-size: 12px;
  color: #874d00;
}
.err {
  padding: 12px;
  background: #fff1f0;
  border: 1px solid #ff4d4f;
  color: #a8071a;
  border-radius: 8px;
}
.cta {
  background: var(--color-primary);
  color: #fff;
  border: none;
  border-radius: 6px;
  padding: 8px 14px;
  cursor: pointer;
  align-self: flex-start;
}
.cta:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.done-bar {
  margin-top: 4px;
}
</style>
