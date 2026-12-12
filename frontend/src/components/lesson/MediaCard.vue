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
  <div class="media-card panel">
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

    <!-- 显影位：真实百分比读数（零动效——红线一.10 知识区禁装饰动画，S0 修复移除扫描带）；
         轮询节奏与已耗时读数仍由 AsyncPlaceholder 承接（进度绑定不变） -->
    <div v-if="props.block.status === 'queued' || props.block.status === 'running'" class="develop">
      <AsyncPlaceholder
        variant="media"
        :status="props.block.status"
        :progress="props.block.progress ?? null"
      />
      <p class="develop-read num">
        {{ LABELS[props.mediaType] }}显影中{{
          props.block.progress == null ? "" : " " + Math.round(props.block.progress) + "%"
        }}
      </p>
    </div>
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
/* 装裱媒体区：.panel 装裱 + r-media 圆角；显影位=呢绒深框（零动效——红线一.10） */
.media-card {
  border-radius: var(--r-media);
  padding: var(--s3) var(--s4);
  display: grid;
  gap: var(--s3);
}

.media-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: var(--s3);
}

.media-title {
  font: 700 var(--fs-small)/1.3 var(--display);
  letter-spacing: .02em;
}

.dislike {
  border: 1px solid var(--hairline);
  background: var(--surface-2);
  border-radius: var(--r-chip);
  padding: var(--s2) var(--s3);
  font: 500 var(--fs-label)/1.4 var(--mono);
  letter-spacing: .06em;
  color: var(--muted);
  cursor: pointer;
  transition: color var(--t-fast) var(--ease-soft), border-color var(--t-fast) var(--ease-soft);
}

.dislike:hover {
  color: var(--accent-deep);
  border-color: var(--accent-deep);
}

/* 显影位：静态深框 + 进度读数（零动效——红线一.10 知识区禁装饰动画） */
.develop {
  position: relative;
  overflow: hidden;
  border-radius: var(--r-media);
  background: var(--guild-deep);
  padding: var(--s3);
  display: grid;
  gap: var(--s2);
}

.develop-read {
  margin: 0;
  color: var(--surface);
  font-size: var(--fs-small);
  letter-spacing: .04em;
}

.player video {
  width: 100%;
  border: 1px solid var(--line);
  border-radius: var(--r-media);
  background: var(--guild-deep);
}

.failed {
  display: grid;
  gap: var(--s2);
  justify-items: start;
}

.err-text {
  margin: 0;
  color: var(--danger);
  font-size: var(--fs-small);
}
</style>
