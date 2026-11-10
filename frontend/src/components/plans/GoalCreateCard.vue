<script setup lang="ts">
// GoalCreateCard（T-028 规则 1）：创建表单=契约 §3 三字段——
// description(1..500)/source_text/diagnostic_id（诊断页 CTA 预填），无 title/target_minutes。
// 走时台化：目标发起单——panel 铭牌 + field/input 刻线表单 + 主钮「创建并开始拆解」。
import { ref } from "vue";

const props = withDefaults(defineProps<{ diagnosticId?: number | null }>(), { diagnosticId: null });
const emit = defineEmits<{
  (e: "submit", form: { description: string; source_text: string; diagnostic_id: number | null }): void;
}>();

const description = ref("");
const sourceText = ref("");

function submit() {
  emit("submit", {
    description: description.value,
    source_text: sourceText.value,
    diagnostic_id: props.diagnosticId,
  });
}
</script>

<template>
  <form class="goal-create" @submit.prevent="submit">
    <p class="col-title block-title">新目标</p>
    <label class="field">
      <span class="field-label">目标描述</span>
      <textarea
        v-model="description"
        class="input"
        rows="3"
        maxlength="500"
        placeholder="用大白话说说你想学什么（1~500 字）"
      ></textarea>
    </label>
    <label class="field">
      <span class="field-label">原文（可选）</span>
      <input v-model="sourceText" class="input" type="text" maxlength="2000" placeholder="想引用的原始描述" />
    </label>
    <!-- diagnostic_id 预填：T-027 CTA 带参，提交体三字段之一 -->
    <input v-if="diagnosticId !== null" type="hidden" name="diagnostic_id" :value="diagnosticId" />
    <p v-if="diagnosticId !== null" class="diag-ref">已关联诊断结果 #{{ diagnosticId }}</p>
    <button class="btn btn-primary" type="submit">创建并开始拆解</button>
  </form>
</template>

<style scoped>
.goal-create {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.col-title {
  margin: 0 0 var(--space-1);
}

.field textarea {
  resize: vertical;
}

.diag-ref {
  font-size: var(--text-xs);
  font-family: var(--font-num);
  color: var(--c-primary);
  margin: 0;
}

.btn {
  align-self: flex-start;
}
</style>
