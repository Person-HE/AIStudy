<script setup lang="ts">
// AsyncPlaceholder = COMP-04 轮系牌（05-设计文档 §11）：等待=轮系牌慢转 + 真实已耗时读数。
// - 摆轮 20s/转（--pallet-t 0..1 → rotate 120deg，rAF 驱动，reduced-motion 停正点不走）；
// - 已耗时读数 1s 步进（真实计时，aria-live=polite）；3s 出「AI 正在思考…」；≥10s 出
//   「可稍后刷新」并进入自动轮询回调位 emit("poll")（2s 间隔至卸载——与 T-046 媒体轮询同节奏）；
// - 无进度不画光程（C8 零假）；failed → 光程冻结不归零 + 码表文案 + 重试（emit retry）。
// 不阻塞学习：本组件是占位视图，真实轮询节流由父级与流服务分工（旧档保留）。
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { ERROR_CODES } from "../../services/errors";

const props = withDefaults(
  defineProps<{
    variant: "text" | "media" | "chat";
    status?: "pending" | "queued" | "running" | "failed";
    /** 进度 0~100（jobs 轮询 payload.progress；无进度隐藏光程） */
    progress?: number | null;
    /** failed 态的错误码（文案走码表镜像） */
    errorCode?: string;
  }>(),
  { status: "running", progress: null, errorCode: "" },
);

const emit = defineEmits<{ (e: "retry"): void; (e: "poll"): void }>();

const THINK_MS = 3000; // 3s 档
const OVERTIME_MS = 10000; // 10s 档
const POLL_MS = 2000; // 自动轮询回调位间隔

const thinking = ref(false);
const overtime = ref(false);
const read = ref("已耗时 00:00 · 读取中");
let t1: number | undefined;
let t2: number | undefined;
let poller: number | undefined;
let raf = 0;
let rafStart = 0;
const timers: number[] = [];

// 显影深度（状态真源 sweepT）：真实进度单向抬升，failed 冻结不回零
const depth = ref(
  typeof props.progress === "number" && Number.isFinite(props.progress)
    ? Math.min(1, Math.max(0, props.progress / 100))
    : 0,
);
watch(
  () => props.progress,
  (p) => {
    if (typeof p === "number" && Number.isFinite(p)) {
      depth.value = Math.max(depth.value, Math.min(1, Math.max(0, p / 100)));
    }
  },
);

// 色温三段（0 冷灰 / 0.5 红热 / 1 白热）
const heatName = computed(() => (depth.value >= 1 ? "hot-3" : depth.value >= 0.5 ? "hot-2" : "hot-1"));

function reduced(): boolean {
  return typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

// 摆轮：单 rAF 写轮内 --pallet-t（组件级，不占根 gauge ticker）
function palletStep(now: number): void {
  const elapsed = ((now - rafStart) / 20000) % 1; // 20s/转（基线 app.js 同参）
  palletEl.style.setProperty("--pallet-t", elapsed.toFixed(4));
  raf = window.requestAnimationFrame(palletStep);
}

let palletEl: HTMLElement | null = null;
function setPallet(el: unknown): void {
  palletEl = (el as HTMLElement) ?? null;
}

function tickRead(sec: number): void {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  read.value = `已耗时 ${pad(m)}:${pad(s)} · ${overtime.value ? "可稍后刷新" : "读取中"}`;
}

onMounted(() => {
  if (props.status === "failed") return;
  // 摆轮慢转（真实现场动画层；reduced-motion 停正点、等待转文字读数）
  if (typeof window !== "undefined" && typeof window.requestAnimationFrame === "function" && !reduced()) {
    rafStart = performance.now();
    raf = window.requestAnimationFrame(palletStep);
  }
  let sec = 0;
  const timer = window.setInterval(() => {
    sec += 1;
    tickRead(sec);
  }, 1000);
  timers.push(timer);
  t1 = window.setTimeout(() => (thinking.value = true), THINK_MS);
  t2 = window.setTimeout(() => {
    overtime.value = true;
    emit("poll"); // ≥10s：进入自动轮询回调位
    poller = window.setInterval(() => emit("poll"), POLL_MS);
  }, OVERTIME_MS);
});

onUnmounted(() => {
  if (t1 !== undefined) window.clearTimeout(t1);
  if (t2 !== undefined) window.clearTimeout(t2);
  if (poller !== undefined) window.clearInterval(poller);
  for (const h of timers) window.clearInterval(h);
  timers.length = 0;
  if (raf) window.cancelAnimationFrame(raf);
  raf = 0;
});
</script>

<template>
  <!-- 读取中：轮系牌 + 骨架 + 真实已耗时读数（终态动效仅 rAF 驱动、静止内容） -->
  <div v-if="props.status !== 'failed'" class="comp-04 placeholder skeleton" data-comp="comp-04" aria-busy="true">
    <div class="pallet-row">
      <span :ref="(el) => setPallet(el)" class="pallet" aria-hidden="true">
        <svg viewBox="0 0 44 44">
          <g class="teeth">
            <path d="M22 6 L28 14 L16 14 Z" />
            <path d="M36.1 30 L27.6 33.6 L33.6 20.6 Z" />
            <path d="M7.9 30 L10.4 20.6 L16.4 33.6 Z" />
          </g>
          <circle cx="22" cy="22" r="3" class="pin" />
        </svg>
      </span>
      <p class="pallet-read" aria-live="polite">{{ read }}<span v-if="thinking"> · AI 正在思考…</span></p>
    </div>

    <div v-if="props.variant === 'text'" class="rows">
      <div class="bar w80"></div>
      <div class="bar w60"></div>
      <div class="bar w70"></div>
    </div>
    <div v-else-if="props.variant === 'media'" class="canvas-frame">
      <div class="bar canvas"></div>
      <div v-if="props.progress !== null" class="progress">
        <span class="progress-fill" :class="heatName" :style="{ width: `${Math.max(0, Math.min(100, depth * 100))}%` }"></span>
      </div>
    </div>
    <div v-else class="rows">
      <div class="bar bubble-l"></div>
      <div class="bar bubble-r"></div>
    </div>
  </div>

  <!-- failed：停轮——光程冻结在已显影深度（不归零）+ 码表文案 + 回炉重试（旧档文案） -->
  <div v-else class="comp-04 failed" data-comp="comp-04" role="alert">
    <div class="failed-sweep">
      <div class="failed-fill" :class="heatName" :style="{ width: `${Math.round(depth * 100)}%` }"></div>
    </div>
    <p class="err-text">{{
      (props.errorCode && ERROR_CODES[props.errorCode]) || "生成失败，可重试"
    }}</p>
    <button class="btn btn-danger" type="button" @click="emit('retry')">回炉重试</button>
  </div>
</template>

<style scoped>
/* 等待占位：次纸面签牌（--surface-2 底 + 纸纤维线框）；骨架条换 --line/--surface-2 材质，无动画类 */
.placeholder,
.failed {
  background: var(--surface-2);
  border: 1px solid var(--line);
  border-radius: var(--r-panel);
  padding: var(--s4);
}

.pallet-row {
  display: flex;
  align-items: center;
  gap: var(--s3);
  margin-bottom: var(--s3);
}

.pallet {
  display: block;
  width: 44px;
  height: 44px;
  transform: rotate(calc(var(--pallet-t) * 120deg));
}

.pallet svg {
  width: 100%;
  height: 100%;
  display: block;
}

.pallet .teeth {
  transform-origin: 22px 22px;
}

.pallet path,
.pallet .pin {
  fill: var(--surface);
  stroke: var(--muted);
  stroke-width: 1.2;
}

.pallet .pin {
  fill: var(--accent);
  stroke: none;
}

.pallet-read {
  margin: 0;
  font-family: var(--mono);
  font-variant-numeric: tabular-nums;
  font-size: var(--fs-small);
  color: var(--ink);
}

.rows {
  display: flex;
  flex-direction: column;
  gap: var(--s2);
}

/* 骨架条：裁切纸条（surface-2/line 交替纹理） */
.bar {
  height: 14px;
  border-radius: var(--r-control);
  background: repeating-linear-gradient(45deg, var(--surface-2), var(--surface-2) 8px, var(--line) 8px, var(--line) 16px);
  border: 1px solid var(--hairline);
}

.w80 { width: 80%; }
.w60 { width: 60%; }
.w70 { width: 70%; }

.canvas-frame {
  display: flex;
  flex-direction: column;
  gap: var(--s2);
}

.bar.canvas {
  height: 0;
  padding-bottom: 56%; /* 16:9 画幅骨架 */
}

.bubble-l { width: 60%; align-self: flex-start; }
.bubble-r { width: 40%; align-self: flex-end; }

.progress {
  height: 4px;
  border-radius: var(--r-slip);
  background: var(--surface);
  border: 1px solid var(--hairline);
  overflow: hidden;
}

.progress-fill {
  display: block;
  height: 100%;
  transition: width var(--t-view) var(--ease-out);
}

/* 显影三段：呢绒绿 → 金深 → 金满（色温读数） */
.hot-1 { background: var(--guild); }
.hot-2 { background: var(--accent-deep); }
.hot-3 { background: var(--accent); }

.failed {
  border-color: rgba(162, 38, 31, 0.45);
}

.failed-sweep {
  height: 4px;
  border-radius: var(--r-slip);
  background: var(--surface);
  border: 1px solid var(--hairline);
  overflow: hidden;
  margin-bottom: var(--s3);
}

.failed-fill {
  height: 100%;
}

.err-text {
  margin: 0 0 var(--s3);
  color: var(--danger);
  font-size: var(--fs-small);
}
</style>
