<script setup lang="ts">
// SelfReport（T-075 规则 2）：自评输入（≤500）+ 提交——契约体 self_report 文本，判定在后端 AI。
// 走时台化：输入件沿用 tokens .input（纸面 hairline 边），计数 mono tabular，主钮 .k-btn.primary。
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
      class="self-input input"
      :maxlength="MAX"
      rows="3"
      placeholder="说说这次复习你记住了多少（≤500 字）"
      :disabled="disabled || busy"
      data-testid="self-report-input"
    ></textarea>
    <div class="row">
      <span class="muted mono">{{ text.length }}/{{ MAX }}</span>
      <button
        type="button"
        class="submit k-btn primary"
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
  gap: var(--space-2);
}
.self-input {
  resize: vertical;
  width: 100%;
  display: block;
  line-height: 1.6;
}
.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}
.muted {
  font-size: var(--text-xs);
  color: var(--c-ink-2);
}
</style>
