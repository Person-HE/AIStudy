<script setup lang="ts">
// 知识点树组件（T-035 规则 2/5）：kp 列表 → 展开 lp chips（/learn/{lpId}）+ expand 按钮。
// 走时台化：轮系牌树——kp 节点=牌面行（k-card），展开=小点刻线 chips（title/{est}min/状态字面量签）；
// 「AI 扩写补体系」=检修主钮（离线/生成中禁用）。
import { ref } from "vue";
import type { KpDetail, PointRow } from "../../services/kbs";

defineProps<{
  points: PointRow[];
  expandedKp: number | null;
  kpDetail: KpDetail | null;
  expandError: string;
  expandBusy: boolean;
  online: boolean;
}>();
const emit = defineEmits<{
  (e: "expand", kpId: number): void;
  (e: "toggle", kpId: number): void;
}>();

const open = ref<Set<number>>(new Set());

function isOpen(kpId: number, fallback: number | null): boolean {
  return open.value.has(kpId) || fallback === kpId;
}

function toggle(kpId: number) {
  if (open.value.has(kpId)) open.value.delete(kpId);
  else open.value.add(kpId);
  emit("toggle", kpId);
}
</script>

<template>
  <!-- 卡片目录树：kp 层级用缩进 + hairline + mono 编号列表达（去容器仍成立）；
       当前展开 kp / 学习中 lp = is-now 金染渐变；小点链接就地展开，非居中 modal。 -->
  <div class="point-tree">
    <div class="tree-head">
      <span class="tree-count label">知识点 · {{ points.length }}</span>
      <button type="button" class="btn btn-primary" :disabled="expandBusy || !online" data-testid="expand-btn" @click="emit('expand', points.length ? points[0]?.kp_id ?? 0 : 0)">
        {{ expandBusy ? "生成中…" : "AI 扩写补体系" }}
      </button>
    </div>
    <p v-if="expandError" class="form-error" role="alert">{{ expandError }}</p>

    <div class="tree" role="list">
      <div
        v-for="kp in points"
        :key="kp.kp_id"
        class="kp"
        :class="{ 'is-now': expandedKp === kp.kp_id }"
        role="listitem"
      >
        <button type="button" class="kp-head" @click="toggle(kp.kp_id)">
          <span class="kp-no num" aria-hidden="true">KP-{{ String(kp.order_index).padStart(3, "0") }}</span>
          <span class="kp-main">
            <span class="kp-title-row">
              <span class="kp-title">{{ kp.title }}</span>
              <span class="chip">{{ kp.lp_count }} 小点</span>
            </span>
            <span class="kp-sum">{{ kp.summary }}</span>
          </span>
        </button>
        <div v-if="isOpen(kp.kp_id, expandedKp ?? -1)" class="lp-list">
          <template v-if="kpDetail && kpDetail.kp_id === kp.kp_id">
            <a
              v-for="lp in kpDetail.points"
              :key="lp.lp_id"
              class="lp-row"
              :class="{ 'is-now': lp.status === '学习中' }"
              :href="`/learn/${lp.lp_id}`"
            >
              <span class="lp-no num" aria-hidden="true">LP-{{ String(lp.lp_id).padStart(3, "0") }}</span>
              <span class="lp-title">{{ lp.title }}</span>
              <span class="lp-min num">{{ lp.est_minutes }}min</span>
              <span
                class="chip status"
                :class="lp.status === '学习中' ? 'is-doing' : lp.status === '待检' ? 'is-await' : lp.status === '已掌握' ? 'is-ok' : ''"
              >{{ lp.status }}</span>
            </a>
          </template>
          <p v-else class="skeleton lp-skeleton">小点加载中…</p>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.point-tree {
  --no-col: 72px;
  --no-gap: var(--s4);
  display: flex;
  flex-direction: column;
  gap: var(--s3);
  min-width: 0;
}

/* 索引轴头：计数 + 扩写主钮，2px 墨线收口 */
.tree-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--s2) var(--s3);
  padding-bottom: var(--s2);
  border-bottom: 2px solid var(--ink);
}

.tree { display: flex; flex-direction: column; }

.kp { border-bottom: 1px solid var(--hairline); }

/* 当前展开 kp：金染渐变（与 slip.is-loud / idxrow--now 同族） */
.kp.is-now {
  background: linear-gradient(90deg, rgba(192, 143, 46, 0.1), rgba(192, 143, 46, 0) 55%);
}

.kp-head {
  display: grid;
  grid-template-columns: var(--no-col) minmax(0, 1fr);
  column-gap: var(--no-gap);
  align-items: start;
  width: 100%;
  padding: var(--s3) var(--s2) var(--s3) 0;
  text-align: left;
}

.kp-head:hover { background: var(--surface-2); }

.kp-no {
  padding-top: 2px;
  font-size: var(--fs-small);
  letter-spacing: 0.08em;
  color: var(--accent-deep);
}

.kp-main { display: flex; flex-direction: column; gap: 2px; min-width: 0; }

.kp-title-row {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: var(--s2);
}

.kp-title {
  font: 700 var(--fs-body) / 1.4 var(--display);
  color: var(--ink);
}

.kp.is-now .kp-title::after {
  content: " · 当前";
  font: 700 var(--fs-label) / 1 var(--mono);
  color: var(--accent-deep);
}

.kp-sum {
  font-size: var(--fs-small);
  color: var(--muted);
  max-width: 60ch;
}

/* 小点层：缩进对齐 kp 主列，hairline 分行 */
.lp-list {
  margin-left: calc(var(--no-col) + var(--no-gap));
  padding-bottom: var(--s2);
}

.lp-row {
  display: grid;
  grid-template-columns: 56px minmax(0, 1fr) auto auto;
  column-gap: var(--s3);
  align-items: baseline;
  padding: var(--s2) var(--s2) var(--s2) 0;
  color: var(--ink);
  text-decoration: none;
}

.lp-row:hover { background: var(--surface-2); }

.lp-row.is-now {
  background: linear-gradient(90deg, rgba(192, 143, 46, 0.1), rgba(192, 143, 46, 0) 55%);
}

.lp-no {
  font-size: var(--fs-label);
  letter-spacing: 0.06em;
  color: var(--accent-deep);
}

.lp-title {
  font-size: var(--fs-body);
  color: var(--ink);
  min-width: 0;
  overflow-wrap: break-word;
}

.lp-min {
  font-size: var(--fs-small);
  color: var(--muted);
}

.lp-skeleton {
  margin: 0;
  padding: var(--s2) 0;
  color: var(--muted);
  font-size: var(--fs-small);
}

@media (max-width: 900px) {
  .point-tree {
    --no-col: 56px;
    --no-gap: var(--s3);
  }

  .lp-row {
    grid-template-columns: 44px minmax(0, 1fr) auto auto;
  }
}
</style>
