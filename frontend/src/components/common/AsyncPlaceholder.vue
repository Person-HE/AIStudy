<script setup lang="ts">
// AsyncPlaceholder（T-045 规则 2；frontend-design §4 #51）→ COMP-04 加热显影件（05-设计文档 §8）：
// 等待=材料受热：ghost 骨架层（text 3 横条 / media 画幅+显影底 / chat 气泡条）之上覆显影遮罩，
// 真实进度（jobs payload p）自左向右显影，色温三段（0 冷灰 / 0.5 红热 / 1 白热）；
// 无进度 → 1.2s 呼吸微升节拍（--reveal-breath，--ease-standard）；failed → 冻结已显影深度
// （重试不归零，C10.1）+ rust 一句 +「回炉重试」。
// 旧档保留：>3s「AI 正在思考…」；≥10s「可稍后刷新」+ emit("poll")（2s 间隔至卸载）。
// 不阻塞学习（#51 定位）：本组件是占位视图，轮询节流由父级与 sse/流服务分工。
import { onMounted, onUnmounted, ref, watch } from "vue";
import { ERROR_CODES } from "../../services/errors";

const props = withDefaults(
  defineProps<{
    variant: "text" | "media" | "chat";
    status?: "pending" | "queued" | "running" | "failed";
    /** 进度 0~100（jobs 轮询 payload.progress；无进度隐藏条） */
    progress?: number | null;
    /** failed 态的错误码（文案走码表镜像） */
    errorCode?: string;
  }>(),
  { status: "running", progress: null, errorCode: "" },
);

const emit = defineEmits<{ (e: "retry"): void; (e: "poll"): void }>();

const THINK_MS = 3000; // 规则 2：3s 档
const OVERTIME_MS = 10000; // 规则 2：10s 档
const POLL_MS = 2000; // 自动轮询回调位间隔（与 T-046 媒体轮询节奏同源）

const thinking = ref(false);
const overtime = ref(false);
let t1: number | undefined;
let t2: number | undefined;
let poller: number | undefined;

// 显影深度（状态真源 revealDepth §10）：只升不降——failed 冻结、重试从冻结续显（C10.1）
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

// 色温三段（C5）：0 冷灰 → 0.5 红热 → 1 白热
function heatClass(): string {
  if (depth.value >= 1) return "hot-3";
  if (depth.value >= 0.5) return "hot-2";
  return "hot-1";
}

onMounted(() => {
  if (props.status === "failed") return;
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
});
</script>

<template>
  <!-- 占位=ghost 骨架 + 显影底：白底 k-card、静态条纹（内容区无游戏化动效——红线 4） -->
  <div v-if="props.status !== 'failed'" class="skeleton placeholder reveal" aria-busy="true">
    <div v-if="props.variant === 'text'" class="rows">
      <div class="bar w80"></div>
      <div class="bar w60"></div>
      <div class="bar w70"></div>
    </div>
    <div v-else-if="props.variant === 'media'" class="canvas-frame">
      <div class="bar canvas"></div>
      <div v-if="props.progress !== null" class="progress">
        <span class="progress-fill" :class="heatClass()" :style="{ width: `${Math.max(0, Math.min(100, depth * 100))}%` }"></span>
      </div>
    </div>
    <div v-else class="rows">
      <div class="bar bubble-l"></div>
      <div class="bar bubble-r"></div>
    </div>
    <p class="thinking" aria-live="polite">
      <span v-if="thinking">AI 正在思考…</span>
      <span v-if="overtime">可稍后刷新</span>
    </p>
  </div>

  <!-- failed：炉冷——冻结显影深度 + 码表文案 + 回炉重试（深度不归零，C10.1） -->
  <div v-else class="failed" role="alert">
    <div class="failed-reveal">
      <div class="failed-heat" :class="heatClass()" :style="{ width: `${Math.round(depth * 100)}%` }"></div>
    </div>
    <p class="err-text">{{
      (props.errorCode && ERROR_CODES[props.errorCode]) || "生成失败，可重试"
    }}</p>
    <button class="cta retry" type="button" @click="emit('retry')">回炉重试</button>
  </div>
</template>

<style scoped>
.placeholder {
  background: var(--surface-paper);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-worn);
  padding: 12px;
}
.rows {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.bar {
  height: 14px;
  border-radius: var(--radius-worn);
  background: repeating-linear-gradient(45deg, var(--surface), var(--surface) 8px, var(--bg-base) 8px, var(--bg-base) 16px);
}
.w80 { width: 80%; }
.w60 { width: 60%; }
.w70 { width: 70%; }
.canvas-frame {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.bar.canvas {
  height: 0;
  padding-bottom: 56%; /* 16:9 画幅骨架 */
  border-radius: var(--radius-worn);
}
.bubble-l { width: 60%; align-self: flex-start; }
.bubble-r { width: 40%; align-self: flex-end; }
.progress {
  height: 8px;
  border-radius: var(--radius-worn);
  background: var(--bg-base);
  overflow: hidden;
}
.progress-fill {
  display: block;
  height: 100%;
  transition: width var(--motion-base) var(--ease-standard);
}
/* 显影色温三段（0 冷灰 / 0.5 红热 / 1 白热——C5） */
.hot-1 { background: var(--text-faint); }
.hot-2 { background: var(--ember-deep); }
.hot-3 { background: var(--accent); }
/* 占位呼吸（无进度时的显影节拍：1.2s 微升——--reveal-breath；reduced-motion 全局压 0.01ms） */
.reveal .bar {
  animation: reveal-breath var(--reveal-breath) var(--ease-standard) infinite alternate;
}
@keyframes reveal-breath {
  from { opacity: 0.72; }
  to { opacity: 1; }
}
.thinking {
  margin: 8px 0 0;
  color: var(--accent-strong);
  font-size: 13px;
}
.failed {
  padding: 12px;
  border: 1px solid color-mix(in oklch, var(--rust) 40%, var(--surface-paper));
  border-radius: var(--radius-worn);
  background: var(--surface-paper);
}
.failed-reveal {
  height: 6px;
  border-radius: var(--radius-worn);
  background: var(--bg-base);
  overflow: hidden;
  margin-bottom: 8px;
}
.failed-heat {
  height: 100%;
}
.err-text {
  margin: 0 0 8px;
  color: var(--rust);
  font-size: 13px;
}
.cta.retry {
  background: var(--accent-strong);
  color: var(--whiteheat);
  border: 1px solid var(--accent-strong);
  border-radius: var(--radius-sm);
  padding: 6px 14px;
  cursor: pointer;
}
</style>
