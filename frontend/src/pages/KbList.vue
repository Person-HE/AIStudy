<script setup lang="ts">
// 库列表页 /knowledge（T-035 规则 1；frontend-design §3.4）——走时台「库房台账」：
// 头行=铭牌题 + 新建库主钮；一库一行 k-card 名牌（名称/描述/计数读数 mono + 两段确认删除钮）。
// UX-003（已批准案单）：全部控件套按钮语义层——主钮=黄铜实底、破坏性=锈红、库名链接=铭牌位；
// 废止原生灰钮三风格并存。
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
      <div class="head-copy">
        <h1 class="block-title">知识库</h1>
        <p class="block-hint">库房台账：一座一牌，计数读数随材料与拆点走</p>
      </div>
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

    <form v-if="showCreate" class="create-form panel" @submit.prevent="submitCreate">
      <label class="field">
        <span class="field-label">名称</span>
        <input v-model="name" class="input" name="kb-name" placeholder="知识库名称（≤50字）" maxlength="50" />
      </label>
      <label class="field">
        <span class="field-label">用途</span>
        <input v-model="description" class="input" name="kb-desc" placeholder="一句话用途（可选）" maxlength="200" />
      </label>
      <div class="form-actions">
        <button type="submit" class="k-btn primary" :disabled="!online || state.creating">
          {{ online ? "创建" : "离线，AI 功能不可用" }}
        </button>
        <button type="button" class="k-btn" @click="showCreate = false">收起</button>
      </div>
      <p v-if="state.formError" class="form-error" role="alert">{{ state.formError }}</p>
    </form>

    <div v-if="state.kbs.length > 0" class="kb-grid">
      <article v-for="kb in state.kbs" :key="kb.kb_id" class="kb-card k-card">
        <RouterLink :to="`/knowledge/${kb.kb_id}`" class="kb-name">{{ kb.name }}</RouterLink>
        <p class="read kb-count">{{ kb.doc_count }} 份资料 · {{ kb.point_count }} 个知识点</p>
        <button
          type="button"
          class="k-btn danger kb-remove"
          :data-confirm="confirmRemove === kb.kb_id"
          @click="requestRemove(kb.kb_id)"
        >
          {{ confirmRemove === kb.kb_id ? "再点一次确认删除" : "删除" }}
        </button>
        <p v-if="kb.description" class="muted kb-desc">{{ kb.description }}</p>
      </article>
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
  padding: var(--space-2) 0 var(--space-12);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-3);
  margin-top: var(--space-2);
}

/* 新建库发起单：刻线表单盘 */
.create-form {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.form-actions {
  display: flex;
  gap: var(--space-2);
}

/* 一库一行铭牌 */
.kb-grid {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.kb-card {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2) var(--space-4);
  padding: var(--space-3) var(--space-4);
  transition: box-shadow var(--dur-1) var(--ease-soft);
}

.kb-card:hover {
  box-shadow: var(--shadow-capsule);
}

.kb-name {
  font-size: var(--text-sm);
  font-weight: 700;
  color: var(--c-ink);
  text-decoration: none;
  border-left: 3px solid var(--c-primary);
  padding-left: var(--space-2);
  transition: color var(--dur-1) var(--ease-soft);
}

.kb-name:hover {
  color: var(--c-primary);
  text-decoration: none;
}

.kb-count {
  margin: 0 0 0 auto;
  font-size: var(--text-xs);
}

.kb-desc {
  flex-basis: 100%;
  margin: 0;
}

.kb-remove {
  flex: none;
}

@media (max-width: 768px) {
  .page-head {
    flex-wrap: wrap;
  }

  .kb-count {
    margin-left: 0;
  }
}
</style>
