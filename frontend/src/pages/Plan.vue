<script setup lang="ts">
// 计划页 /plan（T-028；frontend-design §3.3、interaction-spec §3）。
// 三栏语义落位：目标卡（含拆解占位/失败重试）｜今日清单置顶（勾选+LP chips 跳学习）｜周视（plans 摘要）。
// 看板状态机在 services/plans.ts（轮询/勾选回滚/重拆；逻辑视图分离同 T-027 口径）。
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
    <!-- 规则 5：今日段置顶 -->
    <section class="today-col k-card">
      <p class="col-title">今日 · {{ state.today?.date ?? state.week }}</p>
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
      <section class="goals-col">
        <GoalCreateCard
          v-if="state.goals.length === 0 || diagnosticId !== null"
          :diagnostic-id="diagnosticId"
          @submit="onCreate"
        />
        <p v-if="state.formError" class="form-error">{{ state.formError }}</p>

        <div v-for="g in readyGoals" :key="g.goal_id" class="goal-card k-card">
          <p class="goal-desc">{{ g.description }}</p>
          <p class="muted">目标 #{{ g.goal_id }} · 拆解完成</p>
        </div>

        <div v-for="g in pendingish" :key="g.goal_id" class="goal-card k-card">
          <p class="goal-desc">{{ g.description }}</p>
          <DecomposePlaceholder :decompose="g.decompose" />
        </div>

        <div v-for="g in failedGoals" :key="g.goal_id" class="goal-card k-card">
          <p class="goal-desc">{{ g.description }}</p>
          <DecomposePlaceholder :decompose="g.decompose" @retry="onRetry(g.goal_id)" />
        </div>
      </section>

      <!-- 周视：GET /plans?week 摘要（规则 4）；有未就绪目标时创建入口常驻 -->
      <aside class="side-col">
        <div class="week-card k-card">
          <p class="col-title">本周（{{ state.week }}）</p>
          <ul>
            <li v-for="p in state.plans" :key="p.plan_id">
              {{ p.week_start }} · {{ p.checklist_count }} 项
            </li>
          </ul>
          <p v-if="state.plans.length === 0" class="muted">暂无周计划</p>
        </div>
        <GoalCreateCard
          v-if="state.goals.length > 0 && diagnosticId === null"
          :diagnostic-id="null"
          @submit="onCreate"
        />
      </aside>
    </div>
  </div>
</template>

<style scoped>
.plan-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.cols {
  display: flex;
  gap: 16px;
  align-items: flex-start;
}
.today-col,
.goals-col {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.today-col {
  flex: 1.2;
}
.goals-col {
  flex: 1;
}
.side-col {
  width: 260px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.col-title {
  font-weight: 600;
  margin: 0;
}
.goal-desc {
  margin: 0;
  font-weight: 600;
}
.form-error {
  color: var(--rust);
  font-size: var(--text-xs);
  margin: 0;
}
.muted {
  color: var(--text-faint);
  font-size: var(--text-xs);
}
.week-card ul {
  margin: 0;
  padding-left: 18px;
}
</style>
