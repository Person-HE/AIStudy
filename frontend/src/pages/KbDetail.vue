<script setup lang="ts">
// 库详情页 /knowledge/:kbId（T-035 规则 2~5）：Tab 资料/知识点 + 上传 + 进度轮询 + expand。
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import EmptyState from "../components/common/EmptyState.vue";
import UploadZone from "../components/knowledge/UploadZone.vue";
import DocRow from "../components/knowledge/DocRow.vue";
import PointTree from "../components/knowledge/PointTree.vue";
import { createKbDetail, type DocItem } from "../services/kbs";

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
</script>

<template>
  <div class="kb-detail-page">
    <div class="kb-detail-head">
      <RouterLink to="/knowledge" class="back">← 知识库</RouterLink>
    </div>

    <UploadZone
      v-if="kbId > 0"
      :online="online"
      :uploading="state.uploading"
      @upload="onUpload"
    />
    <p v-if="state.expandError" class="form-error" role="alert">{{ state.expandError }}</p>

    <div class="tabs2 k-tabs" role="tablist">
      <button type="button" :class="{ active: tab === 'docs' }" @click="tab = 'docs'">资料</button>
      <button type="button" :class="{ active: tab === 'points' }" @click="tab = 'points'">知识点</button>
    </div>

    <section v-if="tab === 'docs'">
      <div v-if="state.docs.length > 0" class="doc-list">
        <DocRow
          v-for="d in state.docs"
          :key="d.doc_id"
          :doc="d"
          :online="online"
          @retry="onRetry"
        />
      </div>
      <EmptyState
        v-else-if="!state.loading"
        title="暂无资料"
        hint="上传第一份资料，AI 帮你拆成知识点"
      />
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
      <EmptyState v-else-if="!state.loading" title="还没有知识点" hint="AI 扩写将在资料解析完成后拆出知识点" />
    </section>
  </div>
</template>

<style scoped>
.kb-detail-page {
  max-width: 760px;
  margin: 0 auto;
  padding: 8px 0 40px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.kb-detail-head {
  margin: 8px 0 0;
}
.back {
  color: var(--text-secondary);
  font-size: 13px;
  border-left: 2px solid var(--color-border);
  padding-left: 8px;
}
.back:hover {
  color: var(--accent-strong);
  border-left-color: var(--accent-strong);
  text-decoration: none;
}
.form-error {
  color: var(--rust);
  font-size: 13px;
  margin: 0;
}
</style>
