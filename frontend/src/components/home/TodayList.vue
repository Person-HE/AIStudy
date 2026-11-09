<script setup lang="ts">
// 今日清单区块（T-111 区块①；frontend-design §3.1）：GET /today 点位卡片
// （标题/估时/状态徽标），短按进 /learn/{lp_id}、长按揭锤痕（COMP-02 受锻索引卡，AC-002-1）。
// 空态分流（§3.1）：无任何目标 → 主 CTA「开始诊断」跳 /diagnose；
// 有目标但今日无点位 → 「生成计划」跳 /plan；加载/接口失败 → EmptyState 占位（不白屏）。
import { useRouter } from "vue-router";
import EmptyState from "../common/EmptyState.vue";
import ForgedCard from "../common/ForgedCard.vue";
import type { HomeState } from "../../services/home";

defineProps<{ state: HomeState }>();

const router = useRouter();

function openPoint(to: string): void {
  void router.push(to);
}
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
          <ForgedCard
            v-for="p in item.points"
            :key="p.lp_id"
            :to="`/learn/${p.lp_id}`"
            :title="p.title"
            :est-minutes="p.est_minutes"
            :status="p.status"
            testid="today-point"
            @open="openPoint"
          />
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
</style>
