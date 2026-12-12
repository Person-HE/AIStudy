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
    <!-- 视图题：计划 · 委托板（罗盘站名同源） -->
    <header class="plan-head">
      <p class="head-kicker label">计划 · 委托板</p>
      <h1 class="page-title">工单台</h1>
      <p class="page-sub block-hint">目标拆成小点排进轮系，勾完今天的学习工序</p>
    </header>

    <!-- 规则 5：今日段置顶——委托单钉链（slip 五态 1:1 对应 LearningPoint 状态机） -->
    <section class="today">
      <h2 class="col-title">今日 · {{ state.today?.date ?? state.week }}</h2>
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

    <!-- 目标轮系：ready 出卡片；pending/running 骨架；failed 重试（规则 1/2/3/4） -->
    <section class="goals">
      <h2 class="col-title">目标轮系</h2>
      <GoalCreateCard
        v-if="state.goals.length === 0 || diagnosticId !== null"
        :diagnostic-id="diagnosticId"
        @submit="onCreate"
      />
      <p v-if="state.formError" class="form-error">{{ state.formError }}</p>

      <article v-for="g in readyGoals" :key="g.goal_id" class="goal-row">
        <p class="goal-desc">{{ g.description }}</p>
        <p class="goal-meta read">目标 #{{ g.goal_id }} · 拆解完成</p>
      </article>

      <article v-for="g in pendingish" :key="g.goal_id" class="goal-row">
        <p class="goal-desc">{{ g.description }}</p>
        <DecomposePlaceholder :decompose="g.decompose" />
      </article>

      <article v-for="g in failedGoals" :key="g.goal_id" class="goal-row">
        <p class="goal-desc">{{ g.description }}</p>
        <DecomposePlaceholder :decompose="g.decompose" @retry="onRetry(g.goal_id)" />
      </article>
    </section>

    <!-- 周视：GET /plans?week 摘要（规则 4）；有未就绪目标时创建入口常驻 -->
    <aside class="side-col">
      <div class="week-card panel">
        <h2 class="col-title">本周（{{ state.week }}）</h2>
        <ul class="week-list">
          <li v-for="p in state.plans" :key="p.plan_id">
            <span class="read">{{ p.week_start }} · {{ p.checklist_count }} 项</span>
          </li>
        </ul>
        <p v-if="state.plans.length === 0" class="muted">暂无周计划</p>
      </div>
      <div v-if="state.goals.length > 0 && diagnosticId === null" class="side-form">
        <GoalCreateCard :diagnostic-id="null" @submit="onCreate" />
      </div>
    </aside>
  </div>
</template>

<style scoped>
/* 页面骨架：非对称 7fr/5fr 委托板 + 周视侧栏；≤900 单列重排（非缩放） */
.plan-page {
  display: grid;
  grid-template-columns: minmax(0, 7fr) minmax(280px, 5fr);
  gap: var(--s5) var(--s6);
  align-items: start;
}

/* 视图题 */
.plan-head {
  grid-column: 1 / -1;
  display: grid;
  gap: var(--s2);
}

.head-kicker {
  color: var(--accent-deep);
}

.page-title {
  font: 900 var(--fs-h2) / 1.15 var(--display);
  letter-spacing: -0.02em;
}

/* 分区轴线（今日 / 目标轮系 / 本周）：mono 刻度 + 墨轴 */
.col-title {
  font: 700 var(--fs-small) / 1.4 var(--mono);
  letter-spacing: 0.08em;
  padding-bottom: var(--s2);
  border-bottom: 2px solid var(--ink);
}

/* 主块：今日委托单钉链（纸卡直接钉在羊皮纸底上） */
.today {
  grid-column: 1;
  grid-row: 2;
  display: grid;
  gap: var(--s3);
}

/* 次块：目标轮系 */
.goals {
  grid-column: 1;
  grid-row: 3;
  display: grid;
  gap: var(--s3);
}

/* 侧栏纵轨：跨今日 + 目标两行 */
.side-col {
  grid-column: 2;
  grid-row: 2 / 4;
  display: grid;
  gap: var(--s4);
  align-content: start;
}

.week-card {
  display: grid;
  gap: var(--s2);
}

.week-list {
  list-style: none;
  display: grid;
}

.week-list li {
  padding: var(--s2) 0;
  border-bottom: 1px solid var(--hairline);
}

.week-list li:last-child {
  border-bottom: 0;
}

.week-list .read {
  font-size: var(--fs-label);
}

/* 目标行：刻线分隔的委托登记 */
.goal-row {
  display: grid;
  gap: var(--s1);
  padding: var(--s3) 0;
}

.goal-row + .goal-row {
  border-top: 1px solid var(--hairline);
}

.goal-desc {
  font: 700 var(--fs-body) / 1.5 var(--display);
}

.goal-meta {
  font-size: var(--fs-label);
}

/* ≤900：单列重排（视图题→今日→目标→周视） */
@media (max-width: 900px) {
  .plan-page {
    grid-template-columns: minmax(0, 1fr);
  }

  .today,
  .goals,
  .side-col {
    grid-column: 1;
    grid-row: auto;
  }
}
</style>
