<script setup lang="ts">
// 上传区组件（T-035 规则 2；frontend-design §3.4）：三源 tab——PDF 拖拽/笔记/链接。
// 本地预检：仅 .pdf + ≤20MB（AC-006-2 提前提示），离线时上传按钮禁用（验收 3）。
// 走时台化：三签tab（tabs 语义）+ 放置场（hairline 虚线刻缘、拖入黄铜标注），
// 笔记/链接走 field/input 刻线表单；上传走黄铜主钮。
import { computed, ref } from "vue";
import { MAX_PDF_BYTES } from "../../services/kbs";
import { ERROR_CODES } from "../../services/errors";

const props = defineProps<{ online: boolean; uploading: boolean }>();
const emit = defineEmits<{
  (e: "upload", payload: { file: File } | { note: string } | { link: string }): void;
}>();

const tab = ref<"pdf" | "note" | "link">("pdf");
const noteText = ref("");
const linkUrl = ref("");
const localError = ref("");
const dragover = ref(false);

function pick(e: Event) {
  const input = e.target as HTMLInputElement;
  const f = input.files?.[0];
  if (!f) return;
  localError.value = "";
  if (!f.name.toLowerCase().endsWith(".pdf")) {
    localError.value = ERROR_CODES.UNSUPPORTED_FILE_TYPE;
    input.value = "";
    return;
  }
  if (f.size > MAX_PDF_BYTES) {
    localError.value = ERROR_CODES.FILE_TOO_LARGE;
    input.value = "";
    return;
  }
  emit("upload", { file: f });
  input.value = "";
}

function onDrop(e: DragEvent) {
  dragover.value = false;
  const f = e.dataTransfer?.files?.[0];
  if (!f) return;
  localError.value = "";
  if (!f.name.toLowerCase().endsWith(".pdf")) {
    localError.value = ERROR_CODES.UNSUPPORTED_FILE_TYPE;
    return;
  }
  if (f.size > MAX_PDF_BYTES) {
    localError.value = ERROR_CODES.FILE_TOO_LARGE;
    return;
  }
  emit("upload", { file: f });
}

function onDropover() {
  dragover.value = true;
}

function onDropleave() {
  dragover.value = false;
}

const canSubmit = computed(() => props.online && !props.uploading);

function submit() {
  localError.value = "";
  if (!canSubmit.value) return;
  if (tab.value === "note") {
    const v = noteText.value.trim();
    if (!v) {
      localError.value = "请输入笔记内容";
      return;
    }
    emit("upload", { note: v });
    noteText.value = "";
  } else if (tab.value === "link") {
    const v = linkUrl.value.trim();
    if (!v) {
      localError.value = "请输入链接地址";
      return;
    }
    emit("upload", { link: v });
    linkUrl.value = "";
  }
}
</script>

<template>
  <div class="upload-zone k-card" v-bind="{ 'aria-disabled': !online }">
    <div class="tabs" role="tablist">
      <button type="button" :class="{ active: tab === 'pdf' }" @click="tab = 'pdf'">上传 PDF</button>
      <button type="button" :class="{ active: tab === 'note' }" @click="tab = 'note'">粘贴笔记</button>
      <button type="button" :class="{ active: tab === 'link' }" @click="tab = 'link'">贴链接</button>
    </div>

    <div v-if="tab === 'pdf'">
      <label
        class="dropzone"
        :class="{ dragover, disabled: !canSubmit }"
        @drop="onDrop"
        @dragover.prevent="onDropover"
        @dragleave="onDropleave"
      >
        <span class="dz-mark" aria-hidden="true">▭</span>
        <span class="dz-text">拖拽 PDF 到这里，或点击选择文件</span>
        <input
          type="file"
          class="dz-input"
          data-testid="pdf-input"
          accept="application/pdf"
          :disabled="!canSubmit"
          @change="pick"
        />
      </label>
      <p class="muted">仅 PDF，≤20MB</p>
    </div>
    <div v-else-if="tab === 'note'">
      <textarea
        v-model="noteText"
        class="input note-input"
        name="note-content"
        placeholder="粘贴学习笔记，立即入库"
        :disabled="!canSubmit"
      ></textarea>
    </div>
    <div v-else>
      <input
        v-model="linkUrl"
        class="input link-input"
        type="text"
        name="link-url"
        placeholder="https://…"
        :disabled="!canSubmit"
        @keyup.enter="submit"
      />
    </div>

    <p v-if="localError" class="upload-error" role="alert">{{ localError }}</p>
    <button v-if="tab !== 'pdf'" type="button" class="btn btn-primary k-btn primary" :disabled="!canSubmit" @click="submit">
      {{ uploading ? "上传中…" : "上传" }}
    </button>
  </div>
</template>

<style scoped>
.upload-zone {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: var(--space-4);
  position: relative;
}

.tabs {
  margin-bottom: var(--space-1);
}

.dropzone {
  /* 放置场：hairline 虚线刻缘 + 拖入黄铜描边（拖放可供性；hover 非唯一反馈） */
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-6) var(--space-3);
  border: 1px dashed var(--c-hairline);
  border-radius: var(--radius-plate);
  background: var(--c-surface);
  cursor: pointer;
  transition: border-color var(--dur-1) var(--ease-soft), box-shadow var(--dur-1) var(--ease-soft);
}

.dropzone:hover,
.dropzone.dragover {
  border-color: rgba(149, 112, 31, 0.55);
  box-shadow: var(--shadow-plate);
}

.dropzone.disabled {
  border-color: var(--c-hairline);
  background: var(--c-plate);
  cursor: not-allowed;
}

.dz-mark {
  font-size: var(--text-lg);
  color: var(--c-primary);
  line-height: 1;
}

.dz-text {
  font-size: var(--text-sm);
  color: var(--c-ink-2);
}

.dz-input {
  /* file input 藏进放置场（label 承担点击目标），保留键盘可达 */
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}

.note-input,
.link-input {
  resize: vertical;
}

.upload-error {
  color: var(--c-danger);
  font-size: var(--text-xs);
  margin: 0;
}
</style>
