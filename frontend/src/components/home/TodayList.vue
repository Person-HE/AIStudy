<script setup lang="ts">
// 今日清单区块（T-111 区块①；frontend-design §3.1）：GET /today 点位卡片
// （标题/估时/状态徽标），点击跳 /learn/{lp_id}（AC-002-1 按计划推进）。
// 空态分流（§3.1）：无任何目标 → 主 CTA「开始诊断」跳 /diagnose；
// 有目标但今日无点位 → 「生成计划」跳 /plan；加载/接口失败 → EmptyState 占位（不白屏）。
import EmptyState from "../common/EmptyState.vue";
import type { HomeState } from "../../services/home";

defineProps<{ state: HomeState }>();
</script>

<template>
  <section class="k-card today-block" data-testid="today-block">
    <header class="block-head">
      <h2>今日清单</h2>
    </header>

    <!-- 失败降级（rule 3）：单区块占位 -->
    <EmptyState v-if="state.todayErr" title="今日清单暂不可看" hint="稍后会自动重试" />

    <template v-else-if="state.today">
      <template v-if="state.today.items.length > 0">
        <template v-for="item in state.today.items" :key="item.checklist_item_id">
          <RouterLink
            v-for="p in item.points"
            :key="p.lp_id"
            class="point-card"
            :to="`/learn/${p.lp_id}`"
            data-testid="today-point"
          >
            <span class="point-title">{{ p.title }}</span>
            <span class="point-meta">
              <span class="point-est">{{ p.est_minutes }} 分钟</span>
              <span class="point-status" :class="{ done: p.status === '已掌握' }">{{ p.status }}</span>
            </span>
          </RouterLink>
        </template>
      </template>
      <EmptyState v-else-if="state.today.goals.length === 0" title="还没有学习目标">
        <RouterLink class="k-btn primary" to="/diagnose">开始诊断</RouterLink>
      </EmptyState>
      <EmptyState v-else title="今日暂无点位">
        <RouterLink class="k-btn primary" to="/plan">生成计划</RouterLink>
      </EmptyState>
    </template>

    <EmptyState v-else title="正在载入今日清单…" />
  </section>
</template>

<style scoped>
.today-block {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.block-head h2 {
  margin: 0;
  font-size: 16px;
}
.point-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: 10px;
  color: inherit;
  text-decoration: none;
}
.point-title {
  font-weight: 600;
}
.point-meta {
  display: inline-flex;
  gap: 8px;
  align-items: center;
}
.point-est {
  color: var(--color-text-secondary, #666);
  font-size: 12px;
}
.point-status {
  font-size: 12px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  padding: 2px 8px;
}
.point-status.done {
  border-color: var(--color-accent);
  color: var(--color-accent);
}
</style>
