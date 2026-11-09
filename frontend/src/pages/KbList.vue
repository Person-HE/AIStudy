<script setup lang="ts">
// 库列表页 /knowledge（T-035 规则 1；frontend-design §3.4）。
// UX-003（已批准案单）：全部控件套按钮语义层——主钮=accent-strong 实底 0px 锻件棱角、
// 破坏性=rust、库名链接=锻卡片；废止原生灰钮三风格并存。
import { onBeforeUnmount, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import EmptyState from "../components/common/EmptyState.vue";
import { createKbList } from "../services/kbs";

const route = useRoute();
const router = useRouter();
const board = createKbList();
const state = board.state;

const showCreate = ref(false);
const name = ref("");
const description = ref("");
const confirmRemove = ref<number | null>(null); // 两段确认：点一次→再点确认
const online = ref(true);

function syncOnline() {
  online.value = navigator.onLine;
}
window?.addEventListener?.("online", syncOnline);
window?.addEventListener?.("offline", syncOnline);

onMounted(() => {
  syncOnline();
  board.load();
});
onBeforeUnmount(() => {
  window?.removeEventListener?.("online", syncOnline);
  window?.removeEventListener?.("offline", syncOnline);
});

async function submitCreate() {
  const kbId = await board.create(name.value, description.value);
  if (kbId !== null) {
    showCreate.value = false;
    name.value = "";
    description.value = "";
    router.push(`/knowledge/${kbId}`);
  }
}

async function requestRemove(kbId: number) {
  if (confirmRemove.value !== kbId) {
    confirmRemove.value = kbId; // 第一次点：进入待确认态
    return;
  }
  confirmRemove.value = null;
  await board.remove(kbId);
}
</script>

<template>
  <div class="kb-list-page">
    <header class="page-head">
      <h1>知识库</h1>
      <button
        type="button"
        class="k-btn primary"
        :disabled="!online"
        data-testid="new-kb"
        @click="showCreate = !showCreate"
      >
        新建知识库
      </button>
    </header>

    <form v-if="showCreate" class="create-form k-card" @submit.prevent="submitCreate">
      <label class="field">
        <span class="field-label">名称</span>
        <input v-model="name" name="kb-name" placeholder="知识库名称（≤50字）" maxlength="50" />
      </label>
      <label class="field">
        <span class="field-label">用途</span>
        <input v-model="description" name="kb-desc" placeholder="一句话用途（可选）" maxlength="200" />
      </label>
      <div class="form-actions">
        <button type="submit" class="k-btn primary" :disabled="!online || state.creating">
          {{ online ? "创建" : "离线，AI 功能不可用" }}
        </button>
        <button type="button" class="k-btn secondary" @click="showCreate = false">收起</button>
      </div>
      <p v-if="state.formError" class="form-error" role="alert">{{ state.formError }}</p>
    </form>

    <div v-if="state.kbs.length > 0" class="kb-grid">
      <div v-for="kb in state.kbs" :key="kb.kb_id" class="kb-card k-card">
        <RouterLink :to="`/knowledge/${kb.kb_id}`" class="kb-name">{{ kb.name }}</RouterLink>
        <p class="muted">{{ kb.doc_count }} 份资料 · {{ kb.point_count }} 个知识点</p>
        <button
          type="button"
          class="k-btn danger"
          :data-confirm="confirmRemove === kb.kb_id"
          @click="requestRemove(kb.kb_id)"
        >
          {{ confirmRemove === kb.kb_id ? "再点一次确认删除" : "删除" }}
        </button>
      </div>
    </div>
    <EmptyState v-else-if="!state.loading" title="还没有知识库" hint="点右上角「新建知识库」开始整理学习资料">
      <button type="button" class="k-btn primary" :disabled="!online" @click="showCreate = true">
        新建第一座库
      </button>
    </EmptyState>
  </div>
</template>

<style scoped>
.kb-list-page {
  max-width: 760px;
  margin: 0 auto;
  padding: 8px 0 40px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 8px 0 4px;
}
.page-head h1 {
  margin: 0;
  font-size: 20px;
}
.create-form {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.field-label {
  font-size: 12px;
  color: var(--text-secondary);
}
.field input {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-worn);
  padding: 8px 10px;
  background: var(--surface-paper);
  color: var(--text-primary);
}
.field input:focus {
  border-color: var(--accent-strong);
  outline: 2px solid var(--focus-ring);
  outline-offset: 1px;
}
.form-actions {
  display: flex;
  gap: 8px;
}
.form-error {
  color: var(--rust);
  font-size: 13px;
  margin: 0;
}
.kb-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 12px;
}
.kb-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  align-items: flex-start;
  transition: box-shadow var(--motion-fast) var(--ease-standard);
}
.kb-card:hover {
  box-shadow: var(--shadow-elev-1), var(--hairline);
}
.kb-name {
  font-weight: 600;
  color: var(--text-primary);
  text-decoration: none;
  border-left: 2px solid var(--accent-strong);
  padding-left: 8px;
}
.kb-name:hover {
  text-decoration: none;
  color: var(--accent-strong);
}
.muted {
  color: var(--text-secondary);
  font-size: 12px;
  margin: 0;
}
</style>
