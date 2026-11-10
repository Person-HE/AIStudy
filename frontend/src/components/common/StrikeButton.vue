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
  gap: var(--space-3);
}

/* ---------- COMP-03 表冠钮（基线 app.css §441-528 走时台化） ---------- */
.comp-03 {
  position: relative;
  width: 92px;
  height: 92px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--c-hairline);
  background: var(--c-surface);
  color: var(--c-ink);
  cursor: pointer;
  padding: 0;
  display: grid;
  place-items: center;
  line-height: 1.3;
  box-shadow: var(--shadow-plate);
  transition: box-shadow var(--dur-2) var(--ease-soft), background-color var(--dur-1) var(--ease-soft);
  touch-action: none;
  user-select: none;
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
  stroke: var(--c-plate);
  stroke-width: 4;
}

.crown-charge {
  fill: none;
  stroke: var(--c-primary);
  stroke-width: 4;
  transition: stroke-dashoffset 0ms; /* 蓄力由事件驱动（BAN 动画驱动） */
  stroke-linecap: butt;
}

.crown-knap {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  border: 1px solid var(--c-hairline);
  background-image: repeating-conic-gradient(var(--c-primary) 0deg 9deg, var(--c-brass-deep) 9deg 18deg);
  box-shadow: inset 0 0 0 2px rgba(38, 33, 26, 0.08);
  transition: transform var(--dur-2) var(--ease-press);
}

.comp-03:hover {
  background: #FBF6E8;
  box-shadow: var(--shadow-capsule);
}

.comp-03:hover .crown-knap {
  transform: rotate(9deg); /* hover 蓄势预旋 */
}

.comp-03:focus-visible {
  box-shadow: 0 0 0 2px var(--c-bg), 0 0 0 4px var(--c-primary), var(--shadow-capsule);
}

.comp-03.is-charging {
  box-shadow: 0 3px 0 0 var(--c-brass-deep), var(--shadow-capsule);
}

.comp-03.is-charging::after {
  content: "";
  position: absolute;
  inset: var(--space-1);
  border-radius: inherit;
  background: var(--c-glass); /* 钢化蓝玻璃罩面：仅蓄力瞬间在位 */
  pointer-events: none;
}

.comp-03.is-committed .crown-knap {
  transform: rotate(90deg); /* 落锤旋紧定格 */
  transition-timing-function: var(--ease-snap);
}

.comp-03.is-committed {
  transition-duration: var(--dur-4);
}

.comp-03.is-disabled {
  border-color: rgba(162, 38, 31, 0.55);
  color: var(--c-danger);
}

.comp-03[disabled],
.comp-03.is-disabled {
  opacity: 0.45;
  cursor: not-allowed;
  box-shadow: none;
}

.strike-label {
  position: relative;
  font-size: var(--text-sm);
  text-align: center;
  max-width: 64px;
}

.crown-live {
  font-size: var(--text-xs);
  color: var(--c-ink-2);
  font-variant-numeric: tabular-nums;
  max-width: 12em;
}

.crown-hint {
  display: block;
  margin: var(--space-2) 0 0;
  font-size: var(--text-xs);
  color: var(--c-ink-2);
}
</style>
