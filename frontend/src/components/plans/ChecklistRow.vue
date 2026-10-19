<script setup lang="ts">
// ChecklistRow（T-028 规则 4/5）：日清单行——勾选（done 灰）+ 点位 chips（跳 /learn/{lpId}）。
import { RouterLink } from "vue-router";
import type { TodayItem } from "../../services/plans";

const props = defineProps<{ item: TodayItem }>();
const emit = defineEmits<{ (e: "toggle", item: TodayItem, done: boolean): void }>();

function onChange(e: Event) {
  emit("toggle", props.item, (e.target as HTMLInputElement).checked);
}
</script>

<template>
  <div class="checklist-row" :class="{ done: item.done }">
    <label class="check">
      <input type="checkbox" :checked="item.done" @change="onChange" />
    </label>
    <div class="points">
      <RouterLink
        v-for="p in item.points"
        :key="p.lp_id"
        class="point-chip"
        :to="`/learn/${p.lp_id}`"
        :title="`${p.status} · ${p.est_minutes} 分钟`"
      >
        {{ p.title }}
        <span class="est">{{ p.est_minutes }}min</span>
        <span class="status">{{ p.status }}</span>
      </RouterLink>
    </div>
  </div>
</template>

<style scoped>
.checklist-row {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  padding: 8px 0;
  border-bottom: 1px solid var(--color-border);
}
.checklist-row.done {
  color: #8c8c8c;
  background: var(--color-neutral);
}
.checklist-row.done .point-chip {
  opacity: 0.6;
  text-decoration: line-through;
}
.check input {
  accent-color: var(--color-primary);
}
.points {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.point-chip {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  padding: 4px 8px;
  text-decoration: none;
  color: var(--color-text);
  background: var(--color-bg);
  font-size: 13px;
}
.est {
  color: var(--color-accent);
}
.status {
  color: #8c8c8c;
  font-size: 12px;
}
</style>
