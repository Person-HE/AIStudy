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
      <!-- 委托单钉链：slip 状态 1:1 对应 LearningPoint 状态机字面量（形状+文字双编码） -->
      <div
        v-for="p in item.points"
        :key="p.lp_id"
        class="slip"
        :class="
          p.status === '已掌握'
            ? 'is-mastered'
            : p.status === '需复习'
              ? 'is-review'
              : p.status === '学习中'
                ? 'is-loud'
                : p.status === '待检'
                  ? 'is-checking'
                  : 'is-todo'
        "
      >
        <ForgedCard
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
  </div>
</template>

<style scoped>
.checklist-row {
  display: flex;
  gap: var(--s3);
  align-items: flex-start;
  padding: var(--s2) 0;
}

/* 打卡勾：金褐 */
.check {
  flex: none;
  padding-top: var(--s2);
}

.check input {
  width: 18px;
  height: 18px;
  accent-color: var(--accent-deep);
}

/* 钉链：委托单纵列 */
.points {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: var(--s2);
}

/* 工位卡入单：剥掉卡壳，只留标题+估时+状态签条（slip 材质由全局 .slip 提供） */
.points :deep(.forged-card) {
  min-width: 0;
  padding: 0;
}

/* 抬起 4px 仅限 .slip 本体（全局），内链不再二次位移 */
.points :deep(.forged-card:hover) {
  transform: none;
  box-shadow: none;
}

/* 待检：标题缀朱红「待检」（后端字面量仍在状态签条） */
.points .is-checking :deep(.card-title)::after {
  content: "待检";
  font: 700 var(--fs-label) / 1 var(--mono);
  color: var(--seal);
  margin-left: var(--s2);
  vertical-align: 3px;
}

/* 已掌握：给蜡封「掌握」章（全局 ::after，rotate(-8deg)）让位 */
.points .is-mastered {
  padding-right: calc(44px + var(--s4) + var(--s3));
}

/* 收工行：划痕收灰（静态，无动画） */
.checklist-row.done {
  color: var(--muted);
}

.checklist-row.done :deep(.forged-card) {
  opacity: 0.62;
  text-decoration: line-through;
}
</style>
