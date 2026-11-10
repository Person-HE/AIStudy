<script setup lang="ts">
// MediaCard（T-046 规则 2）：video/说明动态画卡——
// queued/running → AsyncPlaceholder(progress)（2s 轮询由流层完成）；ready → 原生 video 播放器
// （30s 采样 emit sample 喂 study_seconds）；dislike 位仅 UI 反馈（事件类型只认
// tracker 白名单，点击采集由页面级委托承接）；failed → 重试按钮（码表文案）。
// 走时台化：放映位=图纸框（hairline 边 + plate 底），题头签 + 不满意反馈签条。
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
      <button class="btn retry" type="button" @click="emit('retry')">重试</button>
    </div>
  </div>
</template>

<style scoped>
.media-card {
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.media-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.media-title {
  font-size: var(--text-sm);
  color: var(--c-ink);
}

.dislike {
  border: 1px solid var(--c-hairline);
  background: var(--c-surface);
  border-radius: var(--radius-plate);
  padding: var(--space-1) var(--space-2);
  font-size: var(--text-xs);
  cursor: pointer;
  color: var(--c-ink-2);
  transition: border-color var(--dur-1) var(--ease-soft), color var(--dur-1) var(--ease-soft);
}

.dislike:hover {
  border-color: rgba(149, 112, 31, 0.55);
  color: var(--c-primary);
}

.player video {
  width: 100%;
  border: 1px solid var(--c-hairline);
  background: #26211A;
}

.failed {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.err-text {
  margin: 0;
  color: var(--c-danger);
  font-size: var(--text-xs);
}
</style>
