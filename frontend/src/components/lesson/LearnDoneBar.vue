<script setup lang="ts">
// LearnDoneBar（T-046 规则 4）：底栏「学完了」→ complete（study_seconds 采样聚合喂入）；
// 学完回执 chip 即时更新（lp.status 经流层置「待检」）；离线禁用带文案（AC-001-2）。
const props = defineProps<{
  lpStatus: string;
  completing: boolean;
  studySeconds: number; // 0 → 缺省交给后端 est×60
  estMinutes: number;
  offline: boolean;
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
    <button
      class="cta done-btn"
      type="button"
      :disabled="props.offline || props.completing || props.lpStatus !== '学习中'"
      @click="emit('complete')"
    >
      学完了
    </button>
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
  background: var(--color-badge, #e6f4ff);
  color: var(--color-primary, #1677ff);
  border-radius: 10px;
  padding: 2px 10px;
  font-size: 12px;
}
.sampled {
  font-size: 12px;
  color: #666;
}
.off-note {
  margin: 0;
  font-size: 12px;
  color: #874d00;
}
.done-btn {
  margin-left: auto;
  background: var(--color-primary);
  color: #fff;
  border: none;
  border-radius: 6px;
  padding: 8px 18px;
  cursor: pointer;
}
.done-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
