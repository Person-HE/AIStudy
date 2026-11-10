<script setup lang="ts">
// 计划页 /plan（T-028；frontend-design §3.3、interaction-spec §3）——走时台「工单台」：
// 版序：今日清单置顶（勾选 + 小点工位卡跳学习）｜目标轮系（发起单 + 拆解占位/失败重试）｜
// 周视铭牌（plans 摘要读数）。看板状态机在 services/plans.ts（轮询/勾选回滚/重拆；逻辑视图分离同 T-027 口径）。
import { computed, onBeforeUnmount, onMounted } from "vue";
import { useRoute } from "vue-router";
import GoalCreateCard from "../components/plans/GoalCreateCard.vue";
import ChecklistRow from "../components/plans/ChecklistRow.vue";
import DecomposePlaceholder from "../components/plans/DecomposePlaceholder.vue";
import EmptyState from "../components/common/EmptyState.vue";
import { createPlanBoard } from "../services/plans";
import type { GoalCreateForm, TodayItem } from "../services/plans";

const route = useRoute();
const board = createPlanBoard();
const state = board.state;

// T-027 CTA 传参：/plan?diagnostic_id=7 → 创建表单预填
const diagnosticId = computed(() => {
  const raw = route.query.diagnostic_id;
  const n = Number(Array.isArray(raw) ? raw[0] : raw);
  return Number.isInteger(n) && n > 0 ? n : null;
});

const readyGoals = computed(() => state.goals.filter((g) => g.decompose.status === "ready"));
const pendingish = computed(() =>
  state.goals.filter((g) => g.decompose.status === "pending" || g.decompose.status === "running"),
);
const failedGoals = computed(() => state.goals.filter((g) => g.decompose.status === "failed"));

onMounted(() => {
  board.load();
});
onBeforeUnmount(() => board.stopAll());

async function onCreate(form: GoalCreateForm) {
  await board.create(form);
}

async function onRetry(goalId: number) {
  await board.refine(goalId);
}

function onToggle(item: TodayItem, done: boolean) {
  board.toggle(item, done);
}
</script>

<template>
  <div class="plan-page">
    <!-- 标题行 -->
    <div class="page-head">
      <div class="head-copy">
        <h1 class="block-title">工单台</h1>
        <p class="block-hint">目标拆成小点排进轮系，勾完今天的学习工序</p>
      </div>
    </div>

    <!-- 规则 5：今日段置顶 -->
    <section class="today-col k-card">
      <p class="col-title block-title">今日 · {{ state.today?.date ?? state.week }}</p>
      <template v-if="state.today && state.today.items.length > 0">
        <ChecklistRow
          v-for="item in state.today.items"
          :key="item.checklist_item_id"
          :item="item"
          @toggle="onToggle"
        />
      </template>
      <EmptyState v-else title="今日暂无清单" hint="目标拆解完成后，这里会出现当天的学习点位" />
    </section>

    <div class="cols">
      <!-- 目标卡：ready 出卡片；pending/running 骨架；failed 重试（规则 1/2/3/4） -->
      <section class="goals-col k-card">
        <p class="col-title block-title">目标轮系</p>
        <GoalCreateCard
          v-if="state.goals.length === 0 || diagnosticId !== null"
          :diagnostic-id="diagnosticId"
          @submit="onCreate"
        />
        <p v-if="state.formError" class="form-error">{{ state.formError }}</p>

        <div v-for="g in readyGoals" :key="g.goal_id" class="goal-card">
          <p class="goal-desc">{{ g.description }}</p>
          <p class="goal-meta read">目标 #{{ g.goal_id }} · 拆解完成</p>
        </div>

        <div v-for="g in pendingish" :key="g.goal_id" class="goal-card">
          <p class="goal-desc">{{ g.description }}</p>
          <DecomposePlaceholder :decompose="g.decompose" />
        </div>

        <div v-for="g in failedGoals" :key="g.goal_id" class="goal-card">
          <p class="goal-desc">{{ g.description }}</p>
          <DecomposePlaceholder :decompose="g.decompose" @retry="onRetry(g.goal_id)" />
        </div>
      </section>

      <!-- 周视：GET /plans?week 摘要（规则 4）；有未就绪目标时创建入口常驻 -->
      <aside class="side-col">
        <div class="week-card k-card">
          <p class="col-title block-title">本周（{{ state.week }}）</p>
          <ul class="week-list">
            <li v-for="p in state.plans" :key="p.plan_id">
              <span class="read">{{ p.week_start }} · {{ p.checklist_count }} 项</span>
            </li>
          </ul>
          <p v-if="state.plans.length === 0" class="muted">暂无周计划</p>
        </div>
        <div v-if="state.goals.length > 0 && diagnosticId === null" class="side-form k-card">
          <GoalCreateCard :diagnostic-id="null" @submit="onCreate" />
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.plan-page {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.page-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-3);
  margin-top: var(--space-2);
}

/* 今日段：置顶铭牌 */
.today-col {
  padding: var(--space-4) var(--space-6);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.col-title {
  margin: 0 0 var(--space-1);
}

/* 两列工位：目标轮系 + 周视侧栏 */
.cols {
  display: flex;
  gap: var(--space-4);
  align-items: flex-start;
}

.goals-col {
  flex: 1;
  padding: var(--space-4) var(--space-6);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.goal-card {
  padding-top: var(--space-3);
  border-top: 1px solid var(--c-hairline);
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.goal-desc {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--c-ink);
  font-weight: 600;
}

.goal-meta {
  margin: 0;
  font-size: var(--text-xs);
}

/* 周视侧栏 */
.side-col {
  width: 280px;
  flex: none;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.week-card {
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.week-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
}

.week-list li {
  padding: var(--space-1) 0;
  border-bottom: 1px solid var(--c-hairline);
}

.week-list li:last-child {
  border-bottom: none;
}

.week-list .read {
  font-size: var(--text-xs);
}

.side-form {
  padding: var(--space-4);
}

/* ≤768 单列自适应 */
@media (max-width: 768px) {
  .cols {
    flex-direction: column;
  }

  .side-col {
    width: 100%;
  }
}
</style>
