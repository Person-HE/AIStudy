<script setup lang="ts">
// 资料行组件（T-035 规则 2；libs parsing 骨架/ready/failed 重试）。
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
      <span class="status chip">解析中…</span>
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
        class="retry"
        @click="emit('retry', doc)"
      >
        重试
      </button>
    </template>
  </div>
</template>
