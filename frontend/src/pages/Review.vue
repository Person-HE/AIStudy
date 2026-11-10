<script setup lang="ts">
// 复习页 /review（T-075；frontend-design §3.8）：
// 顶部今日待复习大计数 + upcoming 迷你 7 天条；due 语义 tab（今日/逾期/全部，默认 today
// ——后端 Literal 同键）；列表 ReviewCard（title+due chip 逾期红标）→ 重新学 /learn/{lpId} +
// SelfReport ≤500 → POST complete（kept/decayed 判定在后端 AI，契约 §8）；
// 空态「暂无到期复习，去学点新内容」CTA /plan（B4 路径 /plan 非 /plans）；离线提交禁用
// （列表可看，session.offline）；忙碌占位 loading。
import { computed, onMounted } from "vue";
import { RouterLink } from "vue-router";
import EmptyState from "../components/common/EmptyState.vue";
import ReviewCard from "../components/review/ReviewCard.vue";
import UpcomingBar from "../components/review/UpcomingBar.vue";
import { useSessionStore } from "../stores/session";
import { DUE_TABS, createReviewBoard, dueLabel, type DueFilter } from "../services/review";

const board = createReviewBoard();
const state = board.state;
const session = useSessionStore();

const empty = computed(() => !state.loading && state.items.length === 0 && state.errorCode === "");

function failText(): string {
  return state.errorCode ? "复习列表拉取失败，稍后重试" : "";
}

function onSend(item: Parameters<typeof board.complete>[0], text: string): void {
  void board.complete(item, text);
}

onMounted(() => {
  void board.load(state.due);
  void board.loadUpcoming();
  void board.loadTodayCount();
});
</script>

<template>
  <div class="review-page">
    <header class="page-head">
      <div>
        <h1>复习</h1>
        <p class="today-count" data-testid="today-count">
          今日待复习 <b>{{ state.todayCount }}</b> 项
        </p>
      </div>
      <UpcomingBar :items="state.upcoming" />
    </header>

    <div class="due-tabs k-tabs" role="tablist" aria-label="复习范围">
      <button
        v-for="tab in DUE_TABS"
        :key="tab.key"
        type="button"
        role="tab"
        :aria-selected="state.due === tab.key"
        :class="state.due === tab.key ? 'active' : ''"
        @click="board.load(tab.key as DueFilter)"
      >
        {{ tab.label }}
      </button>
    </div>

    <p v-if="failText()" class="fail muted" data-testid="list-error">{{ failText() }}</p>

    <section
      v-if="state.done"
      class="result-banner k-card"
      :class="state.done.result"
      data-testid="result-banner"
    >
      <p class="verdict">{{ state.done.result === "kept" ? "记忆保持" : "需要加密复习" }}</p>
      <p class="muted">
        {{ state.done.title }} · {{ state.done.result === "kept" ? "下一档复习" : "已提前" }}
        {{ dueLabel(state.done.next.due_at) }}
      </p>
      <RouterLink class="relearn" :to="`/learn/${state.done.lp_id}`" data-testid="result-relearn">
        重新学
      </RouterLink>
    </section>

    <div v-if="state.items.length > 0" class="review-list">
      <ReviewCard
        v-for="item in state.items"
        :key="item.review_task_id"
        :item="item"
        :done="state.done && state.done.review_task_id === item.review_task_id ? state.done : null"
        :submitting="state.submittingId === item.review_task_id"
        :offline="session.offline"
        @send="onSend"
      />
    </div>

    <p v-if="state.loading" class="muted loading" data-testid="loading">加载中…</p>

    <EmptyState v-if="empty" title="暂无到期复习" hint="去学点新内容">
      <RouterLink class="cta k-btn primary" to="/plan">去计划</RouterLink>
    </EmptyState>
  </div>
</template>

<style scoped>
.review-page {
  max-width: 760px;
  margin: 0 auto;
  padding: var(--space-2) 0 var(--space-8);
}
.page-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3);
  margin: var(--space-2) 0 var(--space-3);
}
.page-head h1 {
  margin: 0;
  font-size: var(--text-lg);
  line-height: 1.4;
  letter-spacing: 0.01em;
}
.today-count {
  margin: var(--space-1) 0 0;
  color: var(--c-ink-2);
  font-size: var(--text-xs);
}
.today-count b {
  color: var(--c-primary);
  font-size: var(--text-lg);
  font-family: var(--font-num);
  font-variant-numeric: tabular-nums;
}
.due-tabs {
  display: flex;
  gap: var(--space-2);
  border-bottom: 1px solid var(--c-hairline);
  margin-bottom: var(--space-3);
}
.due-tabs button {
  font-size: var(--text-sm);
  color: var(--c-ink-2);
  background: transparent;
  border: none;
  border-bottom: 2px solid transparent;
  padding: var(--space-2) var(--space-3);
  cursor: pointer;
}
.due-tabs button:hover {
  color: var(--c-ink);
}
.due-tabs button.active {
  color: var(--c-ink);
  border-bottom-color: var(--c-primary);
}
.result-banner {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  padding: var(--space-3) var(--space-4);
  margin-bottom: var(--space-3);
}
.result-banner.kept {
  border-color: rgba(47, 109, 85, 0.45);
}
.result-banner.decayed {
  border-color: rgba(162, 38, 31, 0.45);
}
.result-banner p {
  margin: 0 0 var(--space-1);
}
.result-banner .verdict {
  font-weight: 600;
  color: var(--c-ink);
}
.relearn {
  color: var(--c-primary);
  font-size: var(--text-xs);
  text-decoration: none;
  align-self: flex-start;
}
.relearn:hover {
  text-decoration: underline;
}
.muted {
  color: var(--c-ink-2);
  font-size: var(--text-xs);
}
.fail {
  color: var(--c-danger);
}
.cta {
  margin-top: var(--space-2);
}
.loading {
  text-align: center;
  padding: var(--space-3) 0;
}
</style>
