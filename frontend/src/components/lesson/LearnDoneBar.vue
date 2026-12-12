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
  <div class="done-bar panel">
    <div class="done-state">
      <span class="chip status">{{ props.lpStatus }}</span>
      <span class="sampled mono">已学习 {{ Math.floor(props.studySeconds / 60) || props.estMinutes }} 分钟{{
        props.studySeconds > 0 ? "（含视频采样）" : ""
      }}</span>
    </div>
    <p v-if="props.offline" class="off-note">离线中：标记学完需联网</p>
    <p v-else-if="props.error" class="off-note err" role="alert">标记学完失败，请重试</p>
    <!-- 落锤主行动（按住蓄力松手提交；误触物理切断） -->
    <div class="done-action">
      <StrikeButton
        label="学完了"
        :state="props.error ? 'error' : 'idle'"
        :disabled="props.offline || props.completing || props.lpStatus !== '学习中'"
        hint=""
        @strike="emit('complete')"
      />
    </div>
  </div>
</template>

<style scoped>
/* 学完操作杆：状态说明（字面量签条 + 工时读数）在左，落锤主行动在右 */
.done-bar {
  display: flex;
  align-items: center;
  gap: var(--s4);
  flex-wrap: wrap;
}

.done-state {
  display: flex;
  align-items: baseline;
  gap: var(--s3);
  flex-wrap: wrap;
}

.sampled {
  font-size: var(--fs-small);
  color: var(--muted);
}

.off-note {
  margin: 0;
  font-size: var(--fs-small);
  color: var(--muted);
}

.off-note.err {
  color: var(--danger);
}

.done-action {
  margin-left: auto;
}
</style>
