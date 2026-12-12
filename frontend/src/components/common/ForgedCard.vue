<script setup lang="ts">
// ForgedCard 工位卡（COMP-02 擒纵光程，05-设计文档 §9 走时台化重实现）：
// 点位卡面=今日学什么（估时 + 状态字面量签条），锚点原生 click 进学习；
// 擒纵光程只接真实进度：mastery（0..100，知识库详情等来源有值）→ data-progress；
// today 清单（plans 契约体无 mastery 读数）不给光程 —— sweep 停 0，绝不编数字（C8 零假）。
// 指针驻留（C1/C10）：pointerenter/pointermove → --sweep-x 预显 base+0.35；leave/cancel 回真实进度。
// --sweep-x 用 :style 绑定收敛：rest 位 = base（真实进度），hover 预显 = min(1, base+0.35)。
// 废止旧实现：长按揭痕/样板痕面文案/确认点击守卫不再保留（旧锻铁工坊交互与新 COMPONENT 系统不对位）。
// estText 口径不变：unit==="min" → 「5min」（清单 chip）／否则「5 分钟」（首页卡）。
import { computed, ref, watch } from "vue";
import { RouterLink } from "vue-router";

const props = withDefaults(
  defineProps<{
    to: string;
    title: string;
    estMinutes: number;
    status: string;
    /** 卡面估时单位文案：首页卡「5 分钟」/清单 chip「5min」 */
    unit?: string;
    testid?: string;
    compact?: boolean;
    /** 真实掌握度 0..100；缺位（today 契约体无读数）→ 不给光程 */
    mastery?: number | null;
  }>(),
  { unit: "分钟", testid: "", compact: false, mastery: null },
);

const emit = defineEmits<{ (e: "open", to: string): void }>();

// 估时文案：compact 档「5min」（清单 chip 口径）／标准档「5 分钟」（首页卡口径）
const estText = computed(() =>
  props.unit === "min" ? `${props.estMinutes}min` : `${props.estMinutes} ${props.unit}`,
);

// 真实进度（C8）：mastery 仅在 0..100 有效时进 data-progress，一位小数收敛
const base = computed(() => {
  if (typeof props.mastery !== "number" || !Number.isFinite(props.mastery)) return 0;
  return Math.min(1, Math.max(0, props.mastery / 100));
});

const sweeping = computed(() => base.value > 0);

const statusChipClass = computed(() => {
  if (props.status === "已掌握" || props.status === "学习中") return "is-ok";
  if (props.status === "需复习") return "is-await";
  if (props.status === "待检") return "is-await";
  return "";
});

// COMP-02 衍生动作：hover 全卡 = 同一 --sweep-x（enter/leave），open 事件保留（键盘路径）
// rest 位绑 base：真实读数永远显在学校刻度上，hover 只预显 +0.35，不触碰真值。
const sx = ref(sweeping.value ? base.value : 0);
watch(base, (next) => {
  sx.value = next;
});
function onEnter(e: PointerEvent): void {
  if (!sweeping.value || e.pointerType === "touch") return;
  sx.value = Math.min(1, base.value + 0.35);
}
function onLeave(): void {
  if (!sweeping.value) return;
  sx.value = base.value;
}
const sweepStyle = computed(() => ({ "--sweep-x": String(sx.value) }));
</script>

<template>
  <RouterLink
    :to="to"
    class="forged-card comp-02"
    :class="{ compact }"
    :style="sweepStyle"
    :data-testid="testid || undefined"
    :data-progress="sweeping ? base.toFixed(4) : undefined"
    :aria-label="`学习 ${title}`"
    draggable="false"
    @pointerenter="onEnter"
    @pointerleave="onLeave"
    @pointercancel="onLeave"
    @click="emit('open', to)"
  >
    <span class="card-title">{{ title }}</span>
    <span class="plate-meta">
      <span class="chip card-est mono">{{ estText }}</span>
      <span class="estado-chip" :class="statusChipClass">{{ status }}</span>
    </span>
    <span v-if="sweeping" class="sweep-rail" aria-hidden="true">
      <span class="sweep-fill"></span>
    </span>
  </RouterLink>
</template>

<style scoped>
/* 通用卡壳：轻纸签材质——地图节点/委托单钉链两处均以 :deep 剥壳，此处不加厚边框，
   材质落在字体/签条/光程上（根类名 forged-card/comp-02/card-title/estado-chip 契约保留） */
.forged-card {
  display: flex;
  flex-direction: column;
  gap: var(--s2);
  padding: var(--s3) var(--s4);
  color: var(--ink);
  text-decoration: none;
  cursor: pointer;
  user-select: none;
  touch-action: manipulation; /* 触屏滚动不被卡片吞掉 */
}

.card-title {
  font: 700 var(--fs-body) / 1.45 var(--display);
  letter-spacing: -0.01em;
}

.plate-meta {
  display: flex;
  gap: var(--s2);
  align-items: baseline;
}

/* 状态签条：对齐全局 .chip 材质（测试契约保持 estado-chip 钩子） */
.estado-chip {
  display: inline-block;
  font: 500 var(--fs-label) / 1.8 var(--mono);
  padding: 0 var(--s2);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  color: var(--muted);
  background: var(--surface-2);
  white-space: nowrap;
}

.estado-chip.is-ok {
  color: var(--ok);
  border-color: rgba(61, 107, 79, 0.45);
}

.estado-chip.is-await {
  color: var(--accent-deep);
  border-color: rgba(154, 111, 29, 0.45);
}

/* 掌握度光程：纸纤维轨 + 金染（data-progress 起步，hover 预显 +0.35，不触真值） */
.sweep-rail {
  position: relative;
  height: 3px;
  background: var(--line);
  border-radius: var(--r-slip);
  overflow: hidden;
  margin-top: var(--s1);
  display: block;
}

.sweep-fill {
  position: absolute;
  inset: 0 auto 0 0;
  width: calc(var(--sweep-x) * 100%);
  background: var(--accent);
  transition: width var(--t-view) var(--ease-out);
  display: block;
}

/* hover：标题染金（不上浮、不投影——无 hover 三件套） */
.forged-card:hover .card-title {
  color: var(--accent-deep);
}

.forged-card:hover {
  text-decoration: none;
}

.compact {
  padding: var(--s1) var(--s2);
  gap: var(--s1);
  flex-direction: row;
  align-items: baseline;
  justify-content: space-between;
}

.compact .card-title {
  font-size: var(--fs-small);
  line-height: 1.5;
}

.compact .plate-meta {
  gap: var(--s1);
  flex: none;
}

.compact .chip {
  padding: 0;
  border: none;
  background: transparent;
}

.compact .estado-chip {
  padding: 0 var(--s1);
}
</style>
