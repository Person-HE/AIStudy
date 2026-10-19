<script setup lang="ts">
// 库列表页 /knowledge（T-035 规则 1；frontend-design §3.4）。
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
      <button type="button" :disabled="!online" data-testid="new-kb" @click="showCreate = !showCreate">
        新建知识库
      </button>
    </header>

    <form v-if="showCreate" class="create-form k-card" @submit.prevent="submitCreate">
      <input v-model="name" name="kb-name" placeholder="知识库名称（≤50字）" maxlength="50" />
      <input v-model="description" name="kb-desc" placeholder="一句话用途（可选）" maxlength="200" />
      <button type="submit" :disabled="!online || state.creating">
        {{ online ? "创建" : "离线，AI 功能不可用" }}
      </button>
      <p v-if="state.formError" class="form-error" role="alert">{{ state.formError }}</p>
    </form>

    <div v-if="state.kbs.length > 0" class="kb-grid">
      <div v-for="kb in state.kbs" :key="kb.kb_id" class="kb-card k-card">
        <RouterLink :to="`/knowledge/${kb.kb_id}`" class="kb-name">{{ kb.name }}</RouterLink>
        <p class="muted">{{ kb.doc_count }} 份资料 · {{ kb.point_count }} 个知识点</p>
        <button
          type="button"
          class="danger"
          :data-confirm="confirmRemove === kb.kb_id"
          @click="requestRemove(kb.kb_id)"
        >
          {{ confirmRemove === kb.kb_id ? "再点一次确认删除" : "删除" }}
        </button>
      </div>
    </div>
    <EmptyState v-else-if="!state.loading" title="还没有知识库" hint="点右上角「新建知识库」开始整理学习资料" />
  </div>
</template>
