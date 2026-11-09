<script setup lang="ts">
// StrikeButton 锤击确认件（COMP-03，05-设计文档 §8）：提交意愿可视化成蓄力环，
// 误触路径在物理上被切断——落锤（pointerup 达阈值）是唯一 POST 触发点（BAN click 提交）。
// 状态机（契约 C4）：idle→charging→discharged(≥80%)/cancelled(<80%)/cooldown(240ms)/error。
// 键盘等价：Space 按住 ≥300ms 后 keyup=落锤提交；提前 keyup=取消；Enter 走 click 兜底 no-op
// （键盘提交唯一路径=Space，契约 C2；click 不承担 POST 语义）。
// 阈值/窗口只读 §7 token 邻接常量：--press-window 300ms、--cooldown-lock 240ms。
import { computed, ref } from "vue";

const props = withDefaults(
  defineProps<{
    label: string;
    /** idle=可蓄力；error=上次提交失败（rust 提示+可重试） */
    state?: "idle" | "error";
    disabled?: boolean;
    /** 提示文案（aria-describedby + 键盘说明） */
    hint?: string;
  }>(),
  { state: "idle", disabled: false, hint: "按住蓄力到环满后松手提交；键盘按住空格 ≥300ms 松手等效" },
);

const emit = defineEmits<{ (e: "strike"): void }>();

const TH = 0.8; // 阈值 80%（C5）
const CHARGE_MS = 300; // 300ms 环填到 80%（--press-window）
const COOLDOWN_MS = 240; // 冷却锁（--cooldown-lock）

const charge = ref(0); // chargeRatio（状态真源，§10）
const pressed = ref(false);
const cooldown = ref(false);
const ring = ref<SVGCircleElement | null>(null);
const btn = ref<HTMLButtonElement | null>(null);

let t0 = 0;
let raf = 0;

const R = 36; // 环半径 36px（C5）
const C = 2 * Math.PI * R;

const dashOffset = computed(() => `${C * (1 - Math.min(1, Math.max(0, charge.value)))}`);
const canCharge = computed(() => !props.disabled && !cooldown.value);

function tick(): void {
  charge.value = Math.min(1, ((performance.now() - t0) / CHARGE_MS) * TH);
  if (charge.value < 1) raf = requestAnimationFrame(tick);
}

function onPointerDown(e: PointerEvent): void {
  if (!canCharge.value) return;
  (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId); // 按住移出仍收 pointerup（蓄力不丢）
  startCharge();
}

function startCharge(): void {
  if (!canCharge.value) return;
  pressed.value = true;
  t0 = performance.now();
  charge.value = 0;
  cancelAnimationFrame(raf);
  raf = requestAnimationFrame(tick);
}

function release(): void {
  if (!pressed.value) return;
  pressed.value = false;
  cancelAnimationFrame(raf);
  if (charge.value >= TH) {
    emit("strike"); // 落锤=POST 惟一触发点（父层 resolve→刷新 store / reject→error）
    enterCooldown();
  } else {
    snapBack(); // <80%：取消回弹
  }
}

function cancel(): void {
  if (!pressed.value) return;
  pressed.value = false;
  cancelAnimationFrame(raf);
  snapBack();
}

function snapBack(): void {
  charge.value = 0;
}

function enterCooldown(): void {
  cooldown.value = true;
  window.setTimeout(() => {
    cooldown.value = false;
    charge.value = 0;
  }, COOLDOWN_MS);
}

function onKeydown(e: KeyboardEvent): void {
  if (e.code !== "Space" || e.repeat) return;
  e.preventDefault(); // 防页面滚动
  startCharge();
}

function onKeyup(e: KeyboardEvent): void {
  if (e.code !== "Space") return;
  release();
}

function noopClick(e: MouseEvent): void {
  // click 不承担提交（契约 BAN）：拦默认防双发（pointerup 已提交）
  e.preventDefault();
  e.stopPropagation();
}

defineExpose({ btn });
</script>

<template>
  <button
    ref="btn"
    class="strike"
    :class="{ pressed, cooldown, error: state === 'error' }"
    type="button"
    :disabled="disabled"
    :aria-describedby="hint ? 'strike-hint' : undefined"
    @pointerdown="onPointerDown"
    @pointerup="release"
    @pointerleave="cancel"
    @pointercancel="cancel"
    @keydown="onKeydown"
    @keyup="onKeyup"
    @click="noopClick"
  >
    <span class="strike-face">
      <svg class="strike-ring" viewBox="0 0 88 88" aria-hidden="true">
        <circle cx="44" cy="44" :r="R" class="ring-track" />
        <circle
          ref="ring"
          cx="44"
          cy="44"
          :r="R"
          class="ring-charge"
          :stroke-dasharray="String(C)"
          :stroke-dashoffset="dashOffset"
        />
      </svg>
      <span class="strike-hammer" aria-hidden="true"></span>
    </span>
    <span class="strike-label">{{ label }}</span>
  </button>
  <p v-if="hint" id="strike-hint" class="strike-hint">{{ hint }}</p>
</template>

<style scoped>
.strike {
  appearance: none;
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  background: var(--accent-strong);
  color: var(--whiteheat);
  border: 1px solid var(--accent-strong);
  border-radius: var(--radius-sm); /* 锻件棱角 0px */
  cursor: pointer;
  transition: background-color var(--motion-fast) var(--ease-standard),
    box-shadow var(--motion-fast) var(--ease-standard);
}
.strike.pressed {
  transform: scale(0.97); /* 下压 3% */
  background: var(--ember-deep); /* ember-deep 底 */
  border-color: var(--ember-deep);
  box-shadow: var(--pressed-inset);
}
.strike.cooldown {
  cursor: not-allowed;
  opacity: 0.7;
}
.strike.error {
  background: var(--rust);
  border-color: var(--rust);
}
.strike:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.strike-face {
  position: relative;
  width: 20px;
  height: 20px;
  display: inline-flex;
}
.strike-ring {
  position: absolute;
  inset: -14px; /* 环包住锤面（r36 viewBox 88 居中） */
  width: 48px;
  height: 48px;
  left: -14px;
  top: -14px;
  transform: rotate(-90deg);
  pointer-events: none;
}
.ring-track {
  fill: none;
  stroke: color-mix(in oklch, var(--whiteheat) 35%, transparent);
  stroke-width: 3;
}
.ring-charge {
  fill: none;
  stroke: var(--whiteheat);
  stroke-width: 3;
  stroke-linecap: butt;
  transition: stroke-dashoffset 0ms; /* 蓄力由 rAF 写 dashoffset（BAN animation 驱动） */
}
.strike-hammer {
  width: 12px;
  height: 12px;
  background: var(--whiteheat);
  border-radius: 1px; /* 锤头刻痕 */
  align-self: center;
  margin: auto;
  clip-path: polygon(0 0, 100% 0, 100% 55%, 55% 55%, 55% 100%, 0 100%); /* 锤形缺角 */
}
.strike-label {
  font-size: var(--text-sm);
  line-height: 1.2;
  white-space: nowrap;
}
.strike-hint {
  margin: 4px 0 0;
  font-size: var(--text-xs);
  color: var(--text-faint);
}
</style>
