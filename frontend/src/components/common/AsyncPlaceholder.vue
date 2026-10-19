<script setup lang="ts">
// AsyncPlaceholder（T-045 规则 2；frontend-design §4 #51）：
// 进行中 → 骨架（text 3 横条 / media 画幅+进度条 / chat 气泡条）；
// >3s「AI 正在思考…」；≥10s 追加「可稍后刷新」+ emit("poll")（自动轮询回调位，2s 间隔至卸载）；
// failed → 重试按钮 + 码表文案（VIDEO/ANIMATION_GENERATION_FAILED、TEXT_GENERATION_FAILED 等——AC-007-2）。
// 不阻塞学习（#51 定位）：本组件是占位视图，轮询节流由父级与 sse/流服务分工。
import { onMounted, onUnmounted, ref } from "vue";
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
  <!-- 占位骨架：白底 k-card、静态条纹（内容区无游戏化动效——红线 4） -->
  <div v-if="props.status !== 'failed'" class="skeleton placeholder" aria-busy="true">
    <div v-if="props.variant === 'text'" class="rows">
      <div class="bar w80"></div>
      <div class="bar w60"></div>
      <div class="bar w70"></div>
    </div>
    <div v-else-if="props.variant === 'media'" class="canvas-frame">
      <div class="bar canvas"></div>
      <div v-if="props.progress !== null" class="progress">
        <span class="progress-fill" :style="{ width: `${Math.max(0, Math.min(100, props.progress))}%` }"></span>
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

  <!-- failed：码表文案 + 重试（原文/动画/答疑仍可用——AC-007-2） -->
  <div v-else class="failed" role="alert">
    <p class="err-text">{{
      (props.errorCode && ERROR_CODES[props.errorCode]) || "生成失败，可重试"
    }}</p>
    <button class="cta retry" type="button" @click="emit('retry')">重试</button>
  </div>
</template>

<style scoped>
.placeholder {
  background: var(--color-bg, #fff);
  border: 1px solid #eee;
  border-radius: 8px;
  padding: 12px;
}
.rows {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.bar {
  height: 14px;
  border-radius: 4px;
  background: repeating-linear-gradient(45deg, #f5f5f5, #f5f5f5 8px, #efefef 8px, #efefef 16px);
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
  border-radius: 8px;
}
.bubble-l { width: 60%; align-self: flex-start; }
.bubble-r { width: 40%; align-self: flex-end; }
.progress {
  height: 8px;
  border-radius: 4px;
  background: #f0f0f0;
  overflow: hidden;
}
.progress-fill {
  display: block;
  height: 100%;
  background: var(--color-primary, #1677ff);
  transition: width 0.4s ease;
}
.thinking {
  margin: 8px 0 0;
  color: var(--color-accent, #fa8c16);
  font-size: 13px;
}
.failed {
  padding: 12px;
  border: 1px solid #ffccc7;
  border-radius: 8px;
}
.err-text {
  margin: 0 0 8px;
  color: #a8071a;
  font-size: 13px;
}
.cta.retry {
  background: var(--color-primary);
  color: #fff;
  border: none;
  border-radius: 6px;
  padding: 6px 14px;
  cursor: pointer;
}
</style>
