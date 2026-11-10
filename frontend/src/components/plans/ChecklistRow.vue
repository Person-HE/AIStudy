<script setup lang="ts">
// ChecklistRow（T-028 规则 4/5）：日清单行——勾选（done 灰）+ 点位 chips（跳 /learn/{lpId}）。
// 点位 chip = COMP-02 工位卡（compact 档）：短按进学习；today 清单无 mastery → sweep 停 0。
// 走时台化：行=刻线（hairline 分隔），done=收工划痕（划线 + 收灰；无动画）。
import { RouterLink } from "vue-router";
import ForgedCard from "../common/ForgedCard.vue";
import { useRouter } from "vue-router";
import type { TodayItem } from "../../services/plans";

const props = defineProps<{ item: TodayItem }>();
const emit = defineEmits<{ (e: "toggle", item: TodayItem, done: boolean): void }>();
const router = useRouter();

function onChange(e: Event) {
  emit("toggle", props.item, (e.target as HTMLInputElement).checked);
}

function openPoint(to: string): void {
  void router.push(to); // 键盘 Space 短按=进学习（锚点默认 click 不含 Space）
}
</script>

<template>
  <div class="checklist-row" :class="{ done: item.done }">
    <label class="check">
      <input type="checkbox" :checked="item.done" @change="onChange" />
    </label>
    <div class="points">
      <ForgedCard
        v-for="p in item.points"
        :key="p.lp_id"
        :to="`/learn/${p.lp_id}`"
        :title="p.title"
        :est-minutes="p.est_minutes"
        :status="p.status"
        unit="min"
        compact
        @open="openPoint"
      />
    </div>
  </div>
</template>

<style scoped>
.checklist-row {
  display: flex;
  gap: var(--space-2);
  align-items: flex-start;
  padding: var(--space-2) 0;
  border-bottom: 1px solid var(--c-hairline);
}

.checklist-row.done {
  color: var(--c-ink-2);
}

.checklist-row.done .point-chip,
.checklist-row.done :deep(.forged-card) {
  opacity: 0.62;
  text-decoration: line-through;
}

.check input {
  accent-color: var(--c-primary);
}

.points {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  flex: 1;
}
</style>
