<script setup lang="ts">
// DocEditor（2026-12-04 需求② · KB Tool 同款编辑预览）：
// 工具栏（标题/引用/列表/任务/代码块/表格/分隔线）+ 三视图（编辑/分屏/预览）+
// 撤销重做栈（≤100 步）+ 乐观锁保存（409 冲突横幅 → 重载丢弃本地改动）。
// 预览：marked 渲染 → iframe sandbox srcdoc（零脚本执行隔离）；非可编辑类型
// （pdf/link）只读预览。反焦虑口径：无装饰动效。
import { computed, onMounted, ref, watch } from "vue";
import { marked } from "marked";
import { createDocEditor, isEditable, type EditorView } from "../../services/docEditor";

const props = defineProps<{ kbId: number; docId: number }>();
const emit = defineEmits<{ (e: "close"): void }>();

const editor = createDocEditor();
const state = editor.state;
const ta = ref<HTMLTextAreaElement | null>(null);

// ---- 撤销/重做栈（KB 同款：input 快照 ≤100） ----
const undoStack = ref<string[]>([]);
const redoStack = ref<string[]>([]);
let suppressHistory = false;

watch(
  () => state.content,
  (val, old) => {
    if (suppressHistory || old === undefined) return;
    if (undoStack.value.length === 0 || undoStack.value[undoStack.value.length - 1] !== old) {
      undoStack.value.push(old ?? "");
      if (undoStack.value.length > 100) undoStack.value.shift();
      redoStack.value = [];
    }
  },
);

function undo(): void {
  const prev = undoStack.value.pop();
  if (prev === undefined) return;
  redoStack.value.push(state.content);
  suppressHistory = true;
  editor.setContent(prev);
  suppressHistory = false;
}

function redo(): void {
  const next = redoStack.value.pop();
  if (next === undefined) return;
  undoStack.value.push(state.content);
  suppressHistory = true;
  editor.setContent(next);
  suppressHistory = false;
}

// ---- 工具栏命令（KB 同款：行前缀切换 + 选区包裹） ----
function applyPrefix(prefix: string): void {
  const el = ta.value;
  if (el === null) return;
  const start = el.selectionStart;
  const end = el.selectionEnd;
  const text = state.content;
  const lineStart = text.lastIndexOf("\n", start - 1) + 1;
  const lineEnd = end === start && text[end] !== "\n" ? text.indexOf("\n", end) : end;
  const seg = text.slice(lineStart, lineEnd === -1 ? text.length : lineEnd);
  const stripped = seg.replace(/^(#{1,3} |> |- \[[ x]\] |- |\d+\. |```|---\n?)/gm, "");
  let out: string;
  if (prefix === "") out = stripped;
  else out = stripped
    .split("\n")
    .map((line, i) => (prefix === "1. " ? `${i + 1}. ${line}` : prefix + line))
    .join("\n");
  const tail = lineEnd === -1 ? "" : text.slice(lineEnd);
  editor.setContent(text.slice(0, lineStart) + out + tail);
  requestAnimationFrame(() => {
    el.focus();
    el.setSelectionRange(lineStart, lineStart + out.length);
  });
}

function wrapSelection(before: string, after: string): void {
  const el = ta.value;
  if (el === null) return;
  const start = el.selectionStart;
  const end = el.selectionEnd;
  const sel = state.content.slice(start, end) || "文本";
  editor.setContent(
    state.content.slice(0, start) + before + sel + after + state.content.slice(end),
  );
  requestAnimationFrame(() => {
    el.focus();
    el.setSelectionRange(start + before.length, start + before.length + sel.length);
  });
}

const TOOLS: { label: string; title: string; run: () => void }[] = [
  { label: "H2", title: "二级标题", run: () => applyPrefix("## ") },
  { label: "H3", title: "三级标题", run: () => applyPrefix("### ") },
  { label: "❝", title: "引用", run: () => applyPrefix("> ") },
  { label: "•", title: "无序列表", run: () => applyPrefix("- ") },
  { label: "☑", title: "任务列表", run: () => applyPrefix("- [ ] ") },
  { label: "1.", title: "有序列表", run: () => applyPrefix("1. ") },
  { label: "{ }", title: "代码块", run: () => wrapSelection("```\n", "\n```") },
  { label: "▦", title: "表格", run: () => wrapSelection("\n| 列 | 列 |\n| --- | --- |\n| 值 | 值 |\n", "") },
  { label: "—", title: "分隔线", run: () => wrapSelection("\n---\n", "") },
];

const VIEWS: { key: EditorView; label: string }[] = [
  { key: "edit", label: "编辑" },
  { key: "split", label: "分屏" },
  { key: "preview", label: "预览" },
];

// ---- 预览渲染（marked；iframe sandbox 零脚本） ----
const rendered = computed(() => {
  const raw = marked.parse(state.content || "（暂无内容）", { async: false }) as string;
  return `<!doctype html><html><head><meta charset="utf-8"><style>
    body{font:15px/1.75 -apple-system,"Segoe UI",sans-serif;color:#1a1a1a;padding:18px 22px;margin:0}
    h1,h2,h3{font-family:Georgia,serif;line-height:1.3}
    code{background:#f2f2ee;padding:1px 5px;border-radius:4px;font-family:ui-monospace,Consolas,monospace;font-size:13px}
    pre{background:#f6f6f2;padding:12px;border-radius:8px;overflow:auto}
    pre code{background:none;padding:0}
    blockquote{margin:0;padding:2px 14px;border-left:3px solid #c9c4b6;color:#555;background:#faf9f5}
    table{border-collapse:collapse}th,td{border:1px solid #ddd;padding:6px 12px}
    hr{border:none;border-top:1px solid #ddd}
  </style></head><body>${raw}</body></html>`;
});

const editable = computed(() => state.doc !== null && isEditable(state.doc.type));

onMounted(() => {
  void editor.load(props.kbId, props.docId);
});

function onSave(): void {
  void editor.save(props.kbId, props.docId);
}

function onReload(): void {
  void editor.reload(props.kbId, props.docId);
}
</script>

<template>
  <section class="doc-editor panel" data-testid="doc-editor">
    <!-- 编辑器头：文档题 + 关闭 -->
    <header class="ed-head">
      <div class="ed-head-main">
        <p class="ed-kicker label">资料 · 编辑预览</p>
        <h3 class="ed-title">{{ state.doc?.title ?? "…" }}</h3>
      </div>
      <button type="button" class="close-btn" data-testid="editor-close" @click="emit('close')">
        关闭
      </button>
    </header>

    <p v-if="state.errorCode" class="fail muted" data-testid="editor-error">
      正文读取失败（{{ state.errorCode }}），稍后重试
    </p>
    <p v-if="state.loading" class="muted loading" data-testid="editor-loading">加载中…</p>

    <template v-if="state.doc !== null && !state.loading">
      <!-- 工具栏：排版命令 + 视图切换 + 保存（KB 同款形态） -->
      <div v-if="editable" class="ed-toolbar" role="toolbar" aria-label="排版工具">
        <button
          v-for="t in TOOLS"
          :key="t.title"
          type="button"
          class="tool-btn"
          :title="t.title"
          :aria-label="t.title"
          @click="t.run()"
        >
          {{ t.label }}
        </button>
        <span class="tool-sep" aria-hidden="true"></span>
        <button type="button" class="tool-btn" title="撤销" aria-label="撤销" @click="undo">↩</button>
        <button type="button" class="tool-btn" title="重做" aria-label="重做" @click="redo">↪</button>
        <span class="tool-sep" aria-hidden="true"></span>
        <button
          v-for="v in VIEWS"
          :key="v.key"
          type="button"
          class="tool-btn view-btn"
          :class="state.view === v.key ? 'active' : ''"
          @click="editor.setView(v.key)"
        >
          {{ v.label }}
        </button>
        <span class="tool-spacer"></span>
        <span v-if="state.dirty" class="dirty-chip" data-testid="dirty-chip">未保存</span>
        <button
          type="button"
          class="save-btn btn btn-primary"
          data-testid="save-btn"
          :disabled="state.saving || (!state.dirty && !state.conflict)"
          @click="onSave"
        >
          {{ state.saving ? "保存中…" : "保存" }}
        </button>
      </div>

      <!-- 冲突横幅（乐观锁 409）：不覆盖编辑区，显式选择重载或另存 -->
      <div v-if="state.conflict" class="conflict" data-testid="conflict-banner" role="alert">
        <p>文档已在别处被修改——本编辑区内容未覆盖线上版本。</p>
        <button type="button" class="linkbtn" data-testid="reload-btn" @click="onReload">
          放弃本地并重载
        </button>
      </div>

      <!-- 正文区：编辑 / 分屏 / 预览 -->
      <div class="ed-body" :data-view="state.view">
        <textarea
          v-if="editable && state.view !== 'preview'"
          ref="ta"
          class="ed-textarea"
          data-testid="editor-textarea"
          :value="state.content"
          spellcheck="false"
          aria-label="Markdown 源码编辑区"
          @input="editor.setContent(($event.target as HTMLTextAreaElement).value)"
        ></textarea>
        <iframe
          v-if="state.view !== 'edit'"
          class="ed-preview"
          data-testid="editor-preview"
          title="Markdown 预览"
          sandbox=""
          :srcdoc="rendered"
        ></iframe>
        <p v-if="!editable && !state.content" class="muted readonly-hint">
          该类型资料暂无可预览正文（PDF 原文提取失败或链接型资料）
        </p>
      </div>
    </template>
  </section>
</template>

<style scoped>
/* 编辑器面板：hairline 分隔 + mono 读数（KbDetail 同基座变量） */
.doc-editor {
  display: grid;
  gap: var(--s3);
}

.ed-head {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: var(--s3);
}

.ed-head-main {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.ed-kicker {
  color: var(--accent-deep);
}

.ed-title {
  font: 700 var(--fs-body) / 1.5 var(--body);
  overflow-wrap: anywhere;
}

.close-btn {
  padding: 4px 12px;
  font: 600 var(--fs-label) / 1.4 var(--mono);
  letter-spacing: 0.06em;
  color: var(--muted);
  background: var(--surface-2);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  cursor: pointer;
}

.close-btn:hover {
  color: var(--ink);
}

.fail {
  color: var(--danger);
}

.loading {
  text-align: center;
  padding: var(--s3) 0;
}

/* 工具栏 */
.ed-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--s1);
}

.tool-btn {
  min-width: 34px;
  padding: 4px 8px;
  font: 600 var(--fs-label) / 1.4 var(--mono);
  color: var(--ink);
  background: var(--surface-2);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  cursor: pointer;
}

.tool-btn:hover {
  border-color: var(--ink);
}

.tool-btn.active {
  background: var(--ink);
  color: var(--surface);
  border-color: var(--ink);
}

.tool-sep {
  width: 1px;
  height: 20px;
  background: var(--hairline);
  margin: 0 var(--s1);
}

.tool-spacer {
  flex: 1;
}

.dirty-chip {
  font: 600 var(--fs-label) / 1.6 var(--mono);
  color: var(--warn);
  padding: 2px var(--s2);
  border: 1px solid var(--warn);
  border-radius: var(--r-chip);
}

.save-btn:disabled {
  opacity: 0.5;
  cursor: default;
}

/* 冲突横幅 */
.conflict {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--s3);
  padding: var(--s2) var(--s3);
  border: 1px solid var(--warn);
  border-radius: var(--r-chip);
  background: var(--surface-2);
  color: var(--warn);
  font-size: var(--fs-small);
}

/* 正文区：编辑/分屏/预览（grid 双列随视图切换） */
.ed-body {
  display: grid;
  gap: var(--s3);
  min-height: 320px;
}

.ed-body[data-view="split"] {
  grid-template-columns: 1fr 1fr;
}

.ed-textarea {
  min-height: 320px;
  padding: var(--s3);
  font: 400 var(--fs-small) / 1.7 var(--mono);
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--hairline);
  border-radius: var(--r-card);
  resize: vertical;
}

.ed-textarea:focus {
  outline: 2px solid var(--accent);
  outline-offset: -1px;
}

.ed-preview {
  width: 100%;
  min-height: 320px;
  border: 1px solid var(--hairline);
  border-radius: var(--r-card);
  background: var(--surface);
}

.readonly-hint {
  padding: var(--s4) 0;
  text-align: center;
}

/* ≤900：分屏退单列 */
@media (max-width: 900px) {
  .ed-body[data-view="split"] {
    grid-template-columns: 1fr;
  }
}
</style>
