<script setup lang="ts">
// 资料行组件（T-035 规则 2；libs parsing/ready/failed 三态 + 仅 failed&&online 可重试）。
// 走时台化：材料台账行——标题 + 类型/状态签条字面量 + 失败码票 + 重试小钮；
// parsing 态=停转刻线条（skeleton 静场，无匀速闪烁）。
import type { DocItem } from "../../services/kbs";
import { ERROR_CODES } from "../../services/errors";

defineProps<{ doc: DocItem; online: boolean }>();
const emit = defineEmits<{ (e: "retry", doc: DocItem): void }>();

const STATUS_TEXT: Record<string, string> = {
  parsing: "解析中",
  ready: "就绪",
  failed: "失败",
};

const TYPE_TEXT: Record<string, string> = {
  pdf: "PDF",
  note: "笔记",
  link: "链接",
  ai_generated: "AI 扩写",
};
</script>

<template>
  <div class="doc-row" :class="[`status-${doc.status}`]">
    <template v-if="doc.status === 'parsing'">
      <div class="skeleton doc-skeleton" aria-hidden="true"></div>
      <span class="chip status">解析中…</span>
    </template>
    <template v-else>
      <span class="doc-title">{{ doc.title }}</span>
      <span class="chip type">{{ TYPE_TEXT[doc.type] }}</span>
      <span class="chip status">{{ STATUS_TEXT[doc.status] }}</span>
      <span
        v-if="doc.error_code"
        class="chip error"
        role="alert"
      >{{ ERROR_CODES[doc.error_code] ?? doc.error_code }}</span>
      <button
        v-if="doc.status === 'failed' && online"
        type="button"
        class="btn retry"
        @click="emit('retry', doc)"
      >
        重试
      </button>
    </template>
  </div>
</template>

<style scoped>
.doc-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
  padding: var(--space-2) 0;
  border-bottom: 1px solid var(--c-hairline);
}

.doc-title {
  font-size: var(--text-sm);
  color: var(--c-ink);
  margin-right: auto;
}

.doc-skeleton {
  flex: 1;
  height: 14px;
  background: repeating-linear-gradient(45deg, var(--c-surface), var(--c-surface) 8px, var(--c-plate) 8px, var(--c-plate) 16px);
  border: 1px solid var(--c-hairline);
}

.chip.error {
  color: var(--c-danger);
  border-color: rgba(162, 38, 31, 0.4);
}

.retry {
  padding: var(--space-1) var(--space-3);
  font-size: var(--text-xs);
}
</style>
