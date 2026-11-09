<script setup lang="ts">
// LearnDoneBar（T-046 规则 4）：底栏「学完了」= COMP-03 锤击确认件（05-设计文档 §8）——
// 按住蓄力松手才 POST complete（study_seconds 采样聚合喂入），误触物理切断；
// 学完回执 chip 即时更新（lp.status 经流层置「待检」）；离线禁用带文案（AC-001-2）；
// complete 失败 → error 态 rust 面可重试（completeError 由 Learn 页传入）。
import StrikeButton from "../common/StrikeButton.vue";

const props = defineProps<{
  lpStatus: string;
  completing: boolean;
  studySeconds: number; // 0 → 缺省交给后端 est×60
  estMinutes: number;
  offline: boolean;
  error?: boolean; // 上次 complete 失败（completeError 非空）
}>();

const emit = defineEmits<{ (e: "complete"): void }>();
</script>

<template>
  <div class="done-bar k-card">
    <span class="chip status">{{ props.lpStatus }}</span>
    <span class="sampled">已学习 {{ Math.floor(props.studySeconds / 60) || props.estMinutes }} 分钟{{
      props.studySeconds > 0 ? "（含视频采样）" : ""
    }}</span>
    <p v-if="props.offline" class="off-note">离线中：标记学完需联网</p>
    <p v-else-if="props.error" class="off-note err" role="alert">标记学完失败，请重试</p>
    <StrikeButton
      class="done-strike"
      label="学完了"
      :state="props.error ? 'error' : 'idle'"
      :disabled="props.offline || props.completing || props.lpStatus !== '学习中'"
      hint=""
      @strike="emit('complete')"
    />
  </div>
</template>

<style scoped>
.done-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 14px;
}
.chip.status {
  background: color-mix(in oklch, var(--accent) 14%, var(--surface-paper));
  color: var(--accent-strong);
  border-radius: var(--radius-worn);
  padding: 2px 10px;
  font-size: 12px;
}
.sampled {
  font-size: 12px;
  color: var(--text-secondary);
}
.off-note {
  margin: 0;
  font-size: 12px;
  color: var(--ember-deep);
}
.off-note.err {
  color: var(--rust);
}
.done-strike {
  margin-left: auto;
}
</style>
