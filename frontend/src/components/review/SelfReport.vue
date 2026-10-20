<script setup lang="ts">
// SelfReport（T-075 规则 2）：自评输入（≤500）+ 提交——契约体 self_report 文本，判定在后端 AI。
import { ref, computed } from "vue";

const props = defineProps<{ busy?: boolean; disabled?: boolean; maxLength?: number }>();
const emit = defineEmits<{ (e: "send", text: string): void }>();
const MAX = computed(() => props.maxLength ?? 500);
const text = ref("");

function send() {
  if (props.disabled || props.busy || text.value.trim() === "") return;
  const out = text.value;
  text.value = "";
  emit("send", out);
}
</script>

<template>
  <div class="self-report">
    <textarea
      v-model="text"
      class="self-input"
      :maxlength="MAX"
      rows="3"
      placeholder="说说这次复习你记住了多少（≤500 字）"
      :disabled="disabled || busy"
      data-testid="self-report-input"
    ></textarea>
    <div class="row">
      <span class="muted">{{ text.length }}/{{ MAX }}</span>
      <button
        type="button"
        class="submit"
        :disabled="disabled || busy || text.trim().length === 0"
        data-testid="self-report-submit"
        @click="send"
      >
        {{ busy ? "判定中…" : "提交自评" }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.self-report {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.self-input {
  resize: vertical;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  padding: 8px;
  font-size: 13px;
  font: inherit;
}
.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.submit {
  border: none;
  background: var(--color-primary);
  color: #fff;
  border-radius: 16px;
  padding: 6px 16px;
  cursor: pointer;
  font-size: 13px;
}
.submit:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.muted {
  color: #8c8c8c;
  font-size: 12px;
}
</style>
