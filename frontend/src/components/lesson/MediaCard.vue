<script setup lang="ts">
// MediaCard（T-046 规则 2）：video/animation 卡片——
// queued/running → AsyncPlaceholder(progress)+2s 精轮询由流层完成；ready → 原生 video 播放器
// （30s 采样 emit sample 喂 study_seconds——T-047 rule 5；dislike 埋点按 B5 修正：
// 事件类型只能是 tracker 8 白名单，本组件仅 UI 反馈位 + 页面点击域负责 click 采集，
// 不发明 media_dislike 类事件）；failed → 重试按钮（码表文案）。
import AsyncPlaceholder from "../common/AsyncPlaceholder.vue";
import { ERROR_CODES } from "../../services/errors";
import type { MediaBlock, MediaType } from "../../services/learn";

const props = defineProps<{
  mediaType: MediaType;
  block: MediaBlock;
}>();

const emit = defineEmits<{
  (e: "sample", seconds: number): void; // 30s 采样聚合
  (e: "retry"): void; // failed 重试
}>();

const LABELS: Record<MediaType, string> = { video: "3D 讲解视频", animation: "讲解动画" };
const SAMPLE_SECONDS = 30; // T-047 rule 5：30s 采样

let sampledBoundary = 0;

function onTimeupdate(ev: Event): void {
  const video = ev.target as HTMLVideoElement;
  const boundary = Math.floor(video.currentTime / SAMPLE_SECONDS) * SAMPLE_SECONDS;
  if (boundary > sampledBoundary) {
    emit("sample", boundary - sampledBoundary); // 单调增量（seek 回退不重复计）
    sampledBoundary = boundary;
  }
}

function onDislike(): void {
  // B5：无 media_dislike 事件类型；仅 UI 反馈位（点击行为采集由 T-084 全局委托负责）
  const btn = document.getElementById(`dislike-${props.mediaType}`);
  if (btn) btn.textContent = "已反馈";
}
</script>

<template>
  <div class="media-card k-card">
    <div class="media-head">
      <span class="media-title">{{ LABELS[props.mediaType] }}</span>
      <button
        v-if="props.block.status === 'ready'"
        :id="`dislike-${props.mediaType}`"
        class="dislike"
        type="button"
        @click="onDislike"
      >
        不满意?
      </button>
    </div>

    <AsyncPlaceholder
      v-if="props.block.status === 'queued' || props.block.status === 'running'"
      variant="media"
      :status="props.block.status"
      :progress="props.block.progress ?? null"
    />
    <div v-else-if="props.block.status === 'ready' && props.block.file_url" class="player">
      <video
        controls
        preload="metadata"
        :src="props.block.file_url"
        @timeupdate="onTimeupdate"
      ></video>
    </div>
    <div v-else-if="props.block.status === 'failed'" class="failed">
      <p class="err-text">{{
        (props.block.error_code && ERROR_CODES[props.block.error_code]) || "生成失败，可重试"
      }}</p>
      <button class="cta retry" type="button" @click="emit('retry')">重试</button>
    </div>
  </div>
</template>

<style scoped>
.media-card {
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.media-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.media-title {
  font-weight: 600;
  font-size: 14px;
}
.dislike {
  border: 1px solid var(--color-border);
  background: var(--surface-paper);
  border-radius: var(--radius-worn);
  padding: 2px 10px;
  font-size: var(--text-xs);
  cursor: pointer;
  color: var(--text-faint);
}
.player video {
  width: 100%;
  border-radius: var(--radius-md);
  background: oklch(22% 0.012 60);
}
.failed {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.err-text {
  margin: 0;
  color: var(--rust);
  font-size: var(--text-xs);
}
.cta.retry {
  align-self: flex-start;
  background: var(--accent-strong);
  color: var(--whiteheat);
  border: 1px solid var(--accent-strong);
  border-radius: var(--radius-sm);
  padding: 6px 14px;
  cursor: pointer;
}
</style>
