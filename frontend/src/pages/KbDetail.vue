<script setup lang="ts">
// 库详情页 /knowledge/:kbId（T-035 规则 2~5）——走时台「库房内档」：
// 返回位 + 库号铭牌 + 三源入库（UploadZone）+ 资料/知识点两签 tab + 进度轮询 + expand。
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import EmptyState from "../components/common/EmptyState.vue";
import UploadZone from "../components/knowledge/UploadZone.vue";
import DocRow from "../components/knowledge/DocRow.vue";
import PointTree from "../components/knowledge/PointTree.vue";
import DocEditor from "../components/kb/DocEditor.vue";
import { createKbDetail, type DocItem } from "../services/kbs";
import { isEditable } from "../services/docEditor";

const route = useRoute();
const kbId = computed(() => {
  const n = Number(Array.isArray(route.params.kbId) ? route.params.kbId[0] : route.params.kbId);
  return Number.isInteger(n) && n > 0 ? n : 0;
});

const tab = ref<"docs" | "points">(route.query.tab === "points" ? "points" : "docs");
const online = ref(true);

function syncOnline() {
  online.value = navigator.onLine;
}
window?.addEventListener?.("online", syncOnline);
window?.addEventListener?.("offline", syncOnline);

const board = createKbDetail(kbId.value);
const state = board.state;

onMounted(() => {
  syncOnline();
  if (kbId.value > 0) board.load();
});
onBeforeUnmount(() => {
  board.stopAll();
  window?.removeEventListener?.("online", syncOnline);
  window?.removeEventListener?.("offline", syncOnline);
});

type UploadPayload = { file: File } | { note: string } | { link: string };

async function onUpload(p: UploadPayload) {
  await board.upload(p);
}

async function onRetry(doc: DocItem) {
  await board.retryDoc(doc);
}

async function onExpand() {
  await board.expand();
}

async function onToggleKp(kpId: number) {
  await board.openKp(kpId);
}

// ---- 编辑器（2026-12-04 需求②）：点资料行 → 打开正文编辑预览（note/ai_generated 可编辑，
//      pdf/link 只读预览）；关闭回列表并重载（保存后列表 title/状态无需变化，重载保新鲜）。 ----
const editingDocId = ref<number | null>(null);

function onOpenDoc(doc: DocItem): void {
  editingDocId.value = doc.doc_id;
}

function onCloseEditor(): void {
  editingDocId.value = null;
  if (kbId.value > 0) board.load();
}
</script>

<template>
  <div class="kb-detail-page">
    <header class="page-head">
      <RouterLink to="/knowledge" class="back">← 知识库</RouterLink>
      <h1 v-if="kbId > 0" class="block-title">库房 · <span class="mono">#{{ kbId }}</span></h1>
    </header>

    <UploadZone
      v-if="kbId > 0"
      :online="online"
      :uploading="state.uploading"
      @upload="onUpload"
    />
    <p v-if="state.expandError" class="form-error" role="alert">{{ state.expandError }}</p>

    <div class="tabs" role="tablist">
      <button type="button" :class="{ active: tab === 'docs' }" @click="tab = 'docs'">资料</button>
      <button type="button" :class="{ active: tab === 'points' }" @click="tab = 'points'">知识点</button>
    </div>

    <section v-if="tab === 'docs'">
      <!-- 编辑预览层（点资料行打开；关闭回列表） -->
      <DocEditor
        v-if="editingDocId !== null"
        :kb-id="kbId"
        :doc-id="editingDocId"
        @close="onCloseEditor"
      />
      <template v-else>
        <p v-if="state.docs.some((d) => d.status === 'ready')" class="edit-hint muted" data-testid="edit-hint">
          点资料标题或「✎ 编辑」打开编辑预览（笔记/AI 扩写可编辑，PDF/链接只读）
        </p>
        <div v-if="state.docs.length > 0" class="doc-list panel">
          <DocRow
            v-for="d in state.docs"
            :key="d.doc_id"
            :doc="d"
            :online="online"
            :editable="isEditable(d.type)"
            @retry="onRetry"
            @open="onOpenDoc"
          />
        </div>
        <EmptyState
          v-else-if="!state.loading"
          title="暂无资料"
          hint="上传第一份资料，AI 帮你拆成知识点"
        />
      </template>
    </section>

    <section v-else>
      <PointTree
        v-if="state.points.length > 0"
        :points="state.points"
        :expanded-kp="state.expandedKp"
        :kp-detail="state.kpDetail"
        :expand-error="state.expandError"
        :expand-busy="state.uploading"
        :online="online"
        @expand="onExpand"
        @toggle="onToggleKp"
      />
      <EmptyState
        v-else-if="!state.loading"
        title="还没有知识点"
        hint="上传第一份资料，AI 帮你拆成知识点"
      >
        <!-- 空态扩写入口：资料已 ready 但拆点未跑/失败时，UI 也能手动补触发（此前只有 API 可达） -->
        <button
          v-if="state.docs.some((d) => d.status === 'ready')"
          type="button"
          class="btn btn-primary"
          :disabled="state.uploading || !online"
          data-testid="expand-btn-empty"
          @click="onExpand"
        >
          {{ state.uploading ? "生成中…" : "AI 扩写补体系" }}
        </button>
      </EmptyState>
    </section>
  </div>
</template>

<style scoped>
.kb-detail-page {
  max-width: 760px;
  margin: 0 auto;
  padding: var(--space-2) 0 var(--space-12);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

/* 编辑入口引导行：资料 tab 顶部（静置提示零动效） */
.edit-hint {
  font-size: var(--fs-small);
  margin-bottom: var(--s2);
}

.page-head {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--space-1);
  margin-top: var(--space-2);
}

.back {
  font-size: var(--text-xs);
  color: var(--c-ink-2);
  text-decoration: none;
  flex: none;
  transition: color var(--dur-1) var(--ease-soft);
}

.back:hover {
  color: var(--c-primary);
  text-decoration: none;
}

/* 资料台账：行刻线收在同一面内 */
.doc-list {
  display: flex;
  flex-direction: column;
  gap: 0;
  padding: var(--space-2) var(--space-4);
}
</style>
