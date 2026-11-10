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
  <div class="point-tree">
    <div class="tree-head">
      <span class="muted">知识点 · {{ points.length }}</span>
      <button type="button" class="btn" :disabled="expandBusy || !online" data-testid="expand-btn" @click="emit('expand', points.length ? points[0]?.kp_id ?? 0 : 0)">
        {{ expandBusy ? "生成中…" : "AI 扩写补体系" }}
      </button>
    </div>
    <p v-if="expandError" class="expand-error" role="alert">{{ expandError }}</p>

    <div v-for="kp in points" :key="kp.kp_id" class="kp-node k-card">
      <button type="button" class="kp-head" @click="toggle(kp.kp_id)">
        <span class="kp-title">{{ kp.title }}</span>
        <span class="muted">{{ kp.summary }}</span>
        <span class="chip">{{ kp.lp_count }} 小点</span>
      </button>
      <div v-if="isOpen(kp.kp_id, expandedKp ?? -1)" class="lp-list">
        <template v-if="kpDetail && kpDetail.kp_id === kp.kp_id">
          <a
            v-for="lp in kpDetail.points"
            :key="lp.lp_id"
            class="lp-chip"
            :href="`/learn/${lp.lp_id}`"
          >
            <span>{{ lp.title }}</span>
            <span class="muted mono">{{ lp.est_minutes }}min</span>
            <span class="chip status">{{ lp.status }}</span>
          </a>
        </template>
        <p v-else class="skeleton lp-skeleton">小点加载中…</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.point-tree {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.tree-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.tree-head .btn {
  font-size: var(--text-xs);
}

.expand-error {
  color: var(--c-danger);
  font-size: var(--text-xs);
  margin: 0;
}

.kp-node {
  display: flex;
  flex-direction: column;
}

.kp-head {
  display: flex;
  align-items: baseline;
  gap: var(--space-2);
  padding: var(--space-3);
  background: transparent;
  border: none;
  cursor: pointer;
  text-align: left;
  color: inherit;
  font: inherit;
}

.kp-title {
  font-size: var(--text-sm);
  color: var(--c-ink);
}

.kp-head:hover {
  background: var(--c-plate);
}

.kp-head .muted {
  margin-right: auto;
}

.lp-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  padding: 0 var(--space-3) var(--space-3);
  border-top: 1px solid var(--c-hairline);
}

.lp-chip {
  display: flex;
  align-items: baseline;
  gap: var(--space-2);
  padding: var(--space-2) 0;
  color: var(--c-ink);
  text-decoration: none;
  border-bottom: 1px solid var(--c-hairline);
  font-size: var(--text-sm);
  transition: background-color var(--dur-1) var(--ease-soft);
}

.lp-chip:hover {
  background: var(--c-plate);
  text-decoration: none;
}

.lp-chip .muted {
  margin-right: auto;
}

.lp-skeleton {
  padding: var(--space-2) 0;
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--text-xs);
  background: none;
  border: none;
}
</style>
