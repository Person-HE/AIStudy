<script setup lang="ts">
// StrikeButton 表冠旋紧落锤件（COMP-03，05-设计文档 §10）：主操作意愿可视化成旋紧弧，
// 误触路径在物理上被切断——落锤（按住 ≥300ms 且 --crown-t ≥0.8 释放）是唯一 POST 触发点。
// 事件（C1）：pointerdown 起链 / pointermove 切向 dy·0.012 加速 / pointerup 释放判阈 /
// pointercancel 取消回轴；键盘 Enter 直提、Space 长按等价长按。
// 状态机（C3）：idle → charging → committed / cancelled → cooldown(900ms) → idle；disabled 恒 idle。
// 读数零假（C8）：提交回执由父层真实接口回写；本地只负责把真实提交折算 +0.05 步进进 =gauge。
// 无 JS 降级（C5）：普通按钮语义保留（click 由父层自行处理时不经此组件）。
import { computed, ref } from "vue";
import { nudgeGauge } from "./gauge";

const props = withDefaults(
  defineProps<{
    label: string;
    /** idle=可上链；error=上次提交失败（锈红提示+可重试） */
    state?: "idle" | "error";
    disabled?: boolean;
    /** 提示文案（aria-describedby + 键盘说明） */
    hint?: string;
  }>(),
  { state: "idle", disabled: false, hint: "按住表冠旋紧再松手即提交；键盘 Enter 直提、按住空格等效长按" },
);

const emit = defineEmits<{ (e: "strike"): void }>();

const TH = 0.8; // 张力阈值（C10）
const PRESS_MIN_MS = 300; // 按住时长下限（C10）
const COOLDOWN_MS = 900; // §5 峰值冷却 900ms
const MOVE_GAIN = 0.012; // 切向每像素步进（基线 app.js 同参）

const charge = ref(0); // 状态真源 crownT（§10 状态真源表）
const pressed = ref(false);
const cooldown = ref(false);
const live = ref("");
const btn = ref<HTMLButtonElement | null>(null);

let t0 = 0;

const R = 36; // 表冠弧半径（viewBox 92 居中）
const C = 2 * Math.PI * R;

const dashOffset = computed(() => `${C * (1 - Math.min(1, Math.max(0, charge.value)))}`);
const canCharge = computed(() => !props.disabled && !cooldown.value);

function say(msg: string): void {
  live.value = msg;
}

function startCharge(backdatedMs = 0): void {
  if (!canCharge.value) return;
  pressed.value = true;
  charge.value = backdatedMs > 0 ? Math.min(1, (backdatedMs / 1000) * 0.85) : 0;
  t0 = performance.now() - backdatedMs;
  say("上链中… 松手即落锤");
}

function move(e: PointerEvent): void {
  if (!pressed.value) return;
  const dy = Math.max(0, e.movementY || 0);
  charge.value = Math.min(1, charge.value + dy * MOVE_GAIN);
}

function release(): void {
  if (!pressed.value) return;
  pressed.value = false;
  decide(pressMs());
}

function pressMs(): number {
  return performance.now() - t0;
}

/** 释放判阈（C10）：张力 ≥0.8 且按住 ≥300ms → 落锤；否则回轴取消（≤300ms 内归零） */
function decide(heldMs: number): void {
  if (charge.value >= TH && heldMs >= PRESS_MIN_MS) {
    commit();
  } else {
    cancelCharge();
    say("未达阈值已取消回轴");
  }
}

function commit(): void {
  charge.value = 1;
  cooldown.value = true;
  pressed.value = false;
  emit("strike"); // 落锤=POST 惟一触发点（父层 resolve→回写真实进度 / reject→error）
  nudgeGauge(0.05); // §12.2 落锤提交：针 +0.05 步进（真实提交动作驱动）
  say("已提交 · 针已落定");
  window.setTimeout(() => {
    cooldown.value = false;
    charge.value = 0;
    say("再旋一次即可再次提交");
  }, COOLDOWN_MS);
}

function cancelCharge(): void {
  charge.value = 0;
}

function onPointerDown(e: PointerEvent): void {
  if (!canCharge.value) return;
  (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId); // 按住移出仍收 pointerup（上链不丢）
  startCharge();
}

function onKeydown(e: KeyboardEvent): void {
  if (!canCharge.value) return;
  if (e.key === "Enter") {
    e.preventDefault();
    charge.value = Math.max(charge.value, 1); // 直提=满链视作已上满
    decide(Infinity);
  } else if (e.code === "Space" && !e.repeat) {
    e.preventDefault(); // 防页面滚动；repeat 续帧不在长按语义内
    startCharge(400); // 键盘等价长按：预赋 0.85 张力（松手即落锤）
  }
}

function onKeyup(e: KeyboardEvent): void {
  if (e.code !== "Space" || !pressed.value) return;
  charge.value = Math.max(charge.value, 0.85); // 预赋张力与回算时长构成完整长按
  pressed.value = false;
  decide(Infinity);
  e.preventDefault();
}

function noop(): void {
  /* click 不承担提交（C11废止）：仅保留占位，按钮无 click 处理器即无事故触发路径 */
}

defineExpose({ btn });
</script>

<template>
  <span class="crown-wrap">
    <button
      ref="btn"
      class="strike comp-03"
      :class="{ 'is-charging': pressed, 'is-committed': cooldown, 'is-disabled': state === 'error' }"
      type="button"
      :disabled="disabled"
      :aria-describedby="hint ? 'crown-hint' : undefined"
      @pointerdown="onPointerDown"
      @pointermove="move"
      @pointerup="release"
      @pointercancel="cancelCharge"
      @keydown="onKeydown"
      @keyup="onKeyup"
      @click="noop"
    >
      <svg class="crown-dial" viewBox="0 0 92 92" aria-hidden="true">
        <circle cx="46" cy="46" :r="R" class="crown-track" />
        <circle
          cx="46"
          cy="46"
          :r="R"
          class="crown-charge"
          :stroke-dasharray="String(C)"
          :stroke-dashoffset="dashOffset"
        />
      </svg>
      <span class="crown-knap" aria-hidden="true"></span>
      <span class="strike-label">{{ label }}</span>
    </button>
    <span class="crown-live" aria-live="polite">{{ live }}</span>
  </span>
  <p v-if="hint" id="crown-hint" class="crown-hint">{{ hint }}</p>
</template>

<style scoped>
.crown-wrap {
  display: inline-flex;
  align-items: center;
  gap: var(--s3);
}

/* ---------- 落锤主钮（COMP-03 公会化）：墨底主行动钮 + 金弧蓄力环 + 蜡封锤头 ---------- */
.comp-03 {
  position: relative;
  width: 92px;
  height: 92px;
  border: 0;
  border-radius: 50%;
  background: var(--ink);
  color: var(--surface);
  cursor: pointer;
  padding: 0;
  display: grid;
  place-items: center;
  line-height: 1.3;
  box-shadow: var(--bevel-dark), 0 3px 0 rgba(34, 26, 14, 0.35);
  transition: transform var(--t-fast) var(--ease-out), box-shadow var(--t-fast) var(--ease-out);
  touch-action: none;
  user-select: none;
}

/* hover：金环微亮（非唯一反馈——底色/墨色不变） */
.comp-03:hover:not([disabled]):not(.is-disabled) {
  box-shadow: var(--bevel-dark), 0 3px 0 rgba(34, 26, 14, 0.35),
    0 0 0 2px rgba(192, 143, 46, 0.5);
}

/* 按压：下压 2px + 内阴影（与全局 .btn:active 同款） */
.comp-03:active:not([disabled]):not(.is-disabled),
.comp-03.is-charging {
  transform: translateY(2px);
  box-shadow: var(--bevel-dark), inset 0 2px 0 rgba(0, 0, 0, 0.3);
}

.comp-03:focus-visible {
  outline: 2px solid var(--accent-deep);
  outline-offset: 2px;
}

.crown-dial {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  transform: rotate(-90deg);
  pointer-events: none;
}

.crown-track {
  fill: none;
  stroke: var(--line);
  stroke-width: 4;
}

.crown-charge {
  fill: none;
  stroke: var(--accent);
  stroke-width: 4;
  transition: stroke-dashoffset 0ms; /* 蓄力由事件驱动（BAN 动画驱动） */
  stroke-linecap: butt;
}

/* 落锤锤头：蜡封小章（斜置；提交后翻转定格） */
.crown-knap {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--seal);
  box-shadow: 0 1px 0 rgba(34, 26, 14, 0.4);
  transform: rotate(-8deg);
  transition: transform var(--t-ui) var(--ease-out);
}

.comp-03.is-charging::after {
  content: "";
  position: absolute;
  inset: var(--s1);
  border-radius: inherit;
  background: rgba(243, 236, 217, 0.12); /* 纸色罩面：仅蓄力瞬间在位 */
  pointer-events: none;
}

.comp-03.is-committed .crown-knap {
  transform: rotate(172deg); /* 落锤旋紧定格（章面翻转） */
}

/* error 态：蜡封红提示面（描边样式，保留重试语义） */
.comp-03.is-disabled {
  background: var(--surface);
  color: var(--danger);
  border: 1px dashed rgba(162, 38, 31, 0.55);
}

.comp-03[disabled],
.comp-03.is-disabled {
  opacity: 0.45;
  cursor: not-allowed;
  box-shadow: none;
}

.strike-label {
  position: relative;
  font: 700 var(--fs-small) / 1.3 var(--display);
  letter-spacing: 0.02em;
  text-align: center;
  max-width: 64px;
}

.crown-live {
  font-family: var(--mono);
  font-variant-numeric: tabular-nums;
  font-size: var(--fs-label);
  color: var(--muted);
  max-width: 12em;
}

.crown-hint {
  display: block;
  margin: var(--s2) 0 0;
  font-size: var(--fs-label);
  color: var(--muted);
}
</style>
