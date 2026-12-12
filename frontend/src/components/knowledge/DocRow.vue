<script setup lang="ts">
// 资料行组件（T-035 规则 2；libs parsing/ready/failed 三态 + 仅 failed&&online 可重试）。
// 编辑入口（2026-12-04 需求②）：ready 态显示「编辑/预览」链（editable=可编辑类型），
// 点击 emit open → 页内打开 DocEditor。
import type { DocItem } from "../../services/kbs";
import { ERROR_CODES } from "../../services/errors";

const props = defineProps<{ doc: DocItem; online: boolean; editable?: boolean }>();
const emit = defineEmits<{ (e: "retry", doc: DocItem): void; (e: "open", doc: DocItem): void }>();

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

function onOpen(): void {
  if (props.doc.status === "ready") emit("open", props.doc);
}
</script>

<template>
  <!-- COMP-06 索引行 idxrow：mono 编号（金褐）+ 标题（黑体 700）+ 来源行（mono small muted，
       状态签条字面量 + 失败码 + linkbtn 重试）；hairline 分行，去容器仍成立。 -->
  <div class="doc-row" :class="[`status-${doc.status}`]" data-comp="idxrow">
    <template v-if="doc.status === 'parsing'">
      <p class="doc-row__no num">D-{{ String(doc.doc_id).padStart(3, "0") }}</p>
      <div class="skeleton doc-skeleton" aria-hidden="true"></div>
      <span class="chip status is-await">解析中…</span>
    </template>
    <template v-else>
      <p class="doc-row__no num">D-{{ String(doc.doc_id).padStart(3, "0") }}</p>
      <button
        type="button"
        class="doc-row__title as-link"
        data-testid="doc-title-open"
        @click="onOpen"
      >
        {{ doc.title }}
      </button>
      <p class="doc-row__meta">
        <span class="chip type">{{ TYPE_TEXT[doc.type] }}</span>
        <span
          class="chip status"
          :class="doc.status === 'failed' ? 'is-failed' : doc.status === 'ready' ? 'is-ok' : 'is-await'"
        >{{ STATUS_TEXT[doc.status] }}</span>
        <span
          v-if="doc.error_code"
          class="chip error is-failed"
          role="alert"
        >{{ ERROR_CODES[doc.error_code] ?? doc.error_code }}</span>
        <button
          v-if="doc.status === 'failed' && online"
          type="button"
          class="linkbtn retry"
          @click="emit('retry', doc)"
        >
          重试
        </button>
        <button
          v-if="doc.status === 'ready'"
          type="button"
          class="open-btn"
          data-testid="doc-open"
          @click="onOpen"
        >
          {{ editable ? "✎ 编辑" : "👁 预览" }}
        </button>
      </p>
    </template>
  </div>
</template>

<style scoped>
.doc-row {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr);
  column-gap: var(--s4);
  row-gap: var(--s1);
  align-items: start;
  padding: var(--s4) 0;
  border-bottom: 1px solid var(--hairline);
}

/* 编号列：mono 金褐（索引轴） */
.doc-row__no {
  font-size: var(--fs-small);
  letter-spacing: 0.08em;
  color: var(--accent-deep);
}

.doc-row__title {
  font: 700 var(--fs-body) / 1.4 var(--display);
  color: var(--ink);
  min-width: 0;
  overflow-wrap: break-word;
  cursor: pointer;
  text-align: left;
  padding: 0;
  background: none;
  border: none;
}

.doc-row__title.as-link:hover {
  color: var(--accent-deep);
  text-decoration: underline;
}

/* 编辑/预览主按钮：醒目入口（实底主钮，替代弱文字链） */
.open-btn {
  padding: 4px 14px;
  font: 600 var(--fs-label) / 1.6 var(--mono);
  letter-spacing: 0.04em;
  color: var(--surface);
  background: var(--accent-deep);
  border: 1px solid var(--accent-deep);
  border-radius: var(--r-chip);
  cursor: pointer;
  white-space: nowrap;
}

.open-btn:hover {
  background: var(--ink);
  border-color: var(--ink);
}

/* 来源行：签条字面量 + 失败码 + 重试，mono small muted 一行收 */
.doc-row__meta {
  grid-column: 2;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--s2);
  min-width: 0;
}

.doc-row__meta .retry {
  margin-left: auto;
}

/* parsing 态：停转刻线条（skeleton 静场，无匀速闪烁），chip 落第二行 */
.doc-row > .chip {
  grid-column: 2;
  justify-self: start;
}

.doc-skeleton {
  height: 14px;
  min-width: 0;
  background: repeating-linear-gradient(
    45deg,
    var(--surface),
    var(--surface) 8px,
    var(--surface-2) 8px,
    var(--surface-2) 16px
  );
  border: 1px solid var(--hairline);
}

@media (max-width: 900px) {
  .doc-row {
    grid-template-columns: 56px minmax(0, 1fr);
    column-gap: var(--s3);
  }
}
</style>
