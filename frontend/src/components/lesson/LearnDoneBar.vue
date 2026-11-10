<script setup lang="ts">
// LearnDoneBar（T-046 规则 4）：底栏「学完了」= COMP-03 表冠落锤件（05-设计文档 §10）——
// 按住蓄力松手才 POST complete（study_seconds 采样聚合喂入），误触物理切断；
// 学完回执 chip 即时更新（lp.status 经流层置「待检」）；离线禁用带文案（AC-001-2）；
// complete 失败 → error 态锈红面可重试（completeError 由 Learn 页传入）。
// 走时台化：落锤底座条——状态签条（字面量）+ 工时读数（mono）+ 右端表冠落锤位。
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
    <span class="sampled mono">已学习 {{ Math.floor(props.studySeconds / 60) || props.estMinutes }} 分钟{{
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
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
}

.sampled {
  font-size: var(--text-xs);
  color: var(--c-ink-2);
}

.off-note {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--c-ink-2);
}

.off-note.err {
  color: var(--c-danger);
}

.done-strike {
  margin-left: auto;
}
</style>
