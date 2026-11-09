<script setup lang="ts">
// GoalCreateCard（T-028 规则 1）：创建表单=契约 §3 三字段——
// description(1..500)/source_text/diagnostic_id（诊断页 CTA 预填），无 title/target_minutes。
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
  <form class="goal-create k-card" @submit.prevent="submit">
    <p class="col-title">新目标</p>
    <label class="field">
      <span>目标描述</span>
      <textarea
        v-model="description"
        rows="3"
        maxlength="500"
        placeholder="用大白话说说你想学什么（1~500 字）"
      ></textarea>
    </label>
    <label class="field">
      <span>原文（可选）</span>
      <input v-model="sourceText" type="text" maxlength="2000" placeholder="想引用的原始描述" />
    </label>
    <!-- diagnostic_id 预填：T-027 CTA 带参，提交体三字段之一 -->
    <input v-if="diagnosticId !== null" type="hidden" name="diagnostic_id" :value="diagnosticId" />
    <p v-if="diagnosticId !== null" class="diag-ref">已关联诊断结果 #{{ diagnosticId }}</p>
    <button class="cta" type="submit">创建并开始拆解</button>
  </form>
</template>

<style scoped>
.goal-create {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.col-title {
  font-weight: 600;
  margin: 0;
}
.field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
}
.field textarea,
.field input {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-worn);
  padding: 8px;
  font: inherit;
}
.cta {
  background: var(--accent-strong);
  color: var(--whiteheat);
  border: 1px solid var(--accent-strong);
  border-radius: var(--radius-sm);
  padding: 8px 14px;
  cursor: pointer;
  align-self: flex-start;
}
.diag-ref {
  font-size: var(--text-xs);
  color: var(--anneal);
  margin: 0;
}
</style>
