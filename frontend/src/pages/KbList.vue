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
  <!-- 知识 · 图书馆：索引行目录（COMP-06 同族）——mono 编号/计数列金褐 + 黑体标题 + 宋体摘要，
       hairline 分行，库名即就地链接；空库 = 虚线抽屉起点。 -->
  <div class="kb-page">
    <header class="kb-head">
      <p class="kb-kicker label">知识 · 图书馆</p>
      <div class="kb-head__row">
        <h1 class="block-title">知识库</h1>
        <button
          type="button"
          class="btn btn-primary"
          :disabled="!online"
          data-testid="new-kb"
          @click="showCreate = !showCreate"
        >
          新建知识库
        </button>
      </div>
      <p class="kb-sub">库房台账：一座一牌，计数读数随材料与拆点走</p>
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
        <button type="submit" class="btn btn-primary" :disabled="!online || state.creating">
          {{ online ? "创建" : "离线，AI 功能不可用" }}
        </button>
        <button type="button" class="btn btn-ghost" @click="showCreate = false">收起</button>
      </div>
      <p v-if="state.formError" class="form-error" role="alert">{{ state.formError }}</p>
    </form>

    <div v-if="state.kbs.length > 0" class="kb-index" role="list">
      <p class="kb-axis label">目录 · 共 {{ state.kbs.length }} 座</p>
      <article
        v-for="(kb, i) in state.kbs"
        :key="kb.kb_id"
        class="kb-row"
        role="listitem"
        data-comp="idxrow"
      >
        <p class="kb-row__no num">KB-{{ String(i + 1).padStart(3, "0") }}</p>
        <div class="kb-row__main">
          <RouterLink :to="`/knowledge/${kb.kb_id}`" class="kb-row__title">{{ kb.name }}</RouterLink>
          <p class="kb-row__count num">{{ kb.doc_count }} 份资料 · {{ kb.point_count }} 个知识点</p>
          <p v-if="kb.description" class="kb-row__desc">{{ kb.description }}</p>
        </div>
        <button
          type="button"
          class="btn btn-danger kb-row__remove"
          :data-confirm="confirmRemove === kb.kb_id"
          @click="requestRemove(kb.kb_id)"
        >
          {{ confirmRemove === kb.kb_id ? "再点一次确认删除" : "删除" }}
        </button>
      </article>
    </div>
    <EmptyState v-else-if="!state.loading" title="还没有知识库" hint="点右上角「新建知识库」开始整理学习资料">
      <button type="button" class="btn btn-primary" :disabled="!online" @click="showCreate = true">
        新建第一座库
      </button>
    </EmptyState>
  </div>
</template>

<style scoped>
.kb-page {
  display: flex;
  flex-direction: column;
  gap: var(--s5);
  padding-top: var(--s2);
}

/* 头行：kicker + 视图题 + 新建钮（基线右置，非居中 hero） */
.kb-head {
  display: flex;
  flex-direction: column;
  gap: var(--s2);
  max-width: 920px;
}

.kb-kicker {
  color: var(--accent-deep);
}

.kb-head__row {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--s3) var(--s4);
}

.kb-sub {
  font-size: var(--fs-small);
  color: var(--muted);
  max-width: 68ch;
}

/* 新建库发起单：纸面板 + 刻线表单 */
.create-form {
  display: flex;
  flex-direction: column;
  gap: var(--s3);
  max-width: 920px;
}

.form-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--s2);
}

/* 索引行目录：一库一行，hairline 分隔（去容器仍成立） */
.kb-index {
  max-width: 920px;
}

.kb-axis {
  padding-bottom: var(--s2);
  border-bottom: 2px solid var(--ink);
}

.kb-row {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr) auto;
  column-gap: var(--s4);
  align-items: center;
  padding: var(--s4) 0;
  border-bottom: 1px solid var(--hairline);
}

.kb-row__no {
  align-self: start;
  font-size: var(--fs-small);
  letter-spacing: 0.08em;
  color: var(--accent-deep);
}

.kb-row__main {
  display: flex;
  flex-direction: column;
  gap: var(--s1);
  min-width: 0;
}

.kb-row__title {
  align-self: flex-start;
  font: 700 clamp(18px, 1.6vw, 22px) / 1.3 var(--display);
  letter-spacing: -0.01em;
  color: var(--ink);
  text-decoration: none;
}

.kb-row__title:hover {
  color: var(--accent-deep);
  text-decoration: underline;
  text-underline-offset: 3px;
}

.kb-row__count {
  font-size: var(--fs-small);
  letter-spacing: 0.04em;
  color: var(--accent-deep);
}

.kb-row__desc {
  font-size: var(--fs-small);
  color: var(--muted);
  max-width: 60ch;
}

.kb-row__remove {
  justify-self: end;
}

/* ≤900 单列重排（非缩放） */
@media (max-width: 900px) {
  .kb-row {
    grid-template-columns: 56px minmax(0, 1fr);
  }

  .kb-row__no {
    grid-column: 1;
  }

  .kb-row__main {
    grid-column: 2;
  }

  .kb-row__remove {
    grid-column: 2;
    justify-self: start;
    margin-top: var(--s2);
  }
}
</style>
