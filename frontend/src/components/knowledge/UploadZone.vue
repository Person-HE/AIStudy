<script setup lang="ts">
// 上传区组件（T-035 规则 2；frontend-design §3.4）：三源 tab——PDF 拖拽/笔记/链接。
// 本地预检：仅 .pdf + ≤20MB（AC-006-2 提前提示），离线时上传按钮禁用（验收 3）。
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
    <div class="tabs k-tabs" role="tablist">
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
        name="note-content"
        placeholder="粘贴学习笔记，立即入库"
        :disabled="!canSubmit"
      ></textarea>
    </div>
    <div v-else>
      <input
        v-model="linkUrl"
        type="text"
        name="link-url"
        placeholder="https://…"
        :disabled="!canSubmit"
        @keyup.enter="submit"
      />
    </div>

    <p v-if="localError" class="upload-error" role="alert">{{ localError }}</p>
    <button v-if="tab !== 'pdf'" type="button" class="k-btn primary" :disabled="!canSubmit" @click="submit">
      {{ uploading ? "上传中…" : "上传" }}
    </button>
  </div>
</template>

<style scoped>
.upload-zone {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.tabs {
  margin-bottom: 2px;
}
.dropzone {
  /* 放置目标：1px 铁温虚线边界 + 落点高亮（拖放可供性） */
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 20px 12px;
  border: 1px dashed var(--accent-strong);
  border-radius: var(--radius-worn);
  background: var(--surface);
  cursor: pointer;
  transition: background-color var(--motion-fast) var(--ease-standard),
    border-color var(--motion-fast) var(--ease-standard);
}
.dropzone:hover,
.dropzone.dragover {
  background: color-mix(in oklch, var(--accent) 8%, var(--surface));
  border-style: solid;
}
.dropzone.disabled {
  border-color: var(--color-border);
  background: var(--bg-base);
  cursor: not-allowed;
}
.dz-mark {
  font-size: 20px;
  color: var(--accent-strong);
  line-height: 1;
}
.dz-text {
  font-size: 13px;
  color: var(--text-secondary);
}
.dz-input {
  /* file input 藏进放置区（label 承担点击目标），保留键盘可达 */
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}
.upload-zone {
  position: relative;
}
.muted {
  margin: 0;
  color: var(--text-secondary);
  font-size: 12px;
}
.upload-zone textarea,
.upload-zone input[name="link-url"] {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-worn);
  padding: 8px 10px;
  font: inherit;
  resize: vertical;
  background: var(--surface-paper);
  color: var(--text-primary);
}
.upload-error {
  color: var(--rust);
  font-size: 13px;
  margin: 0;
}
</style>
