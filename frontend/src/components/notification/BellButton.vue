<script setup lang="ts">
// 顶栏铃铛（T-095）：unread_count 角标（≤99 原数、>99 显 99+）、点击下拉最近条目；
// 下拉内 tab 过滤（unread|read|all，非独立路由 B4）、列表逐条已读（B19 无 read-all）、
// 空态 EmptyState「暂无通知」、push 开关入口（关断提示「站内通知仍会保留」）。
import { onBeforeUnmount, onMounted, ref } from "vue";
import EmptyState from "../common/EmptyState.vue";
import NoticeItem from "./NoticeItem.vue";
import { badgeLabel, useNoticeStore, type NoticeStatusTab } from "../../stores/notice";

const store = useNoticeStore();
const open = ref(false);
const wrap = ref<HTMLDivElement | null>(null);

const TABS: { key: NoticeStatusTab; title: string }[] = [
  { key: "unread", title: "未读" },
  { key: "read", title: "已读" },
  { key: "all", title: "全部" },
];

function toggle() {
  open.value = !open.value;
  if (open.value) void store.loadRecent(); // 打开即按当前 tab 刷新
}

async function switchTab(tab: NoticeStatusTab) {
  if (store.statusTab === tab) return;
  store.statusTab = tab;
  await store.loadRecent();
}

async function onTogglePush(event: Event) {
  const on = (event.target as HTMLInputElement).checked;
  await store.setPushEnabled(on); // 关断提示在本组件提示位渲染（非 toast）
}

function onDocClick(event: MouseEvent) {
  if (open.value && wrap.value && !wrap.value.contains(event.target as Node)) {
    open.value = false;
  }
}

onMounted(() => {
  store.startPolling(); // 首次拉取+60s 轮询（rule 1）
  document.addEventListener("mousedown", onDocClick);
});
onBeforeUnmount(() => {
  store.stopPolling();
  document.removeEventListener("mousedown", onDocClick);
});
</script>

<template>
  <div ref="wrap" class="bell-wrap">
    <button class="notice-bell" type="button" @click="toggle" title="通知">
      通知<span v-if="badgeLabel(store.unreadCount)" class="badge">{{
        badgeLabel(store.unreadCount)
      }}</span>
    </button>

    <div v-if="open" class="panel" role="dialog" aria-label="通知">
      <div class="tabs">
        <button
          v-for="t in TABS"
          :key="t.key"
          type="button"
          class="tab"
          :class="{ active: store.statusTab === t.key }"
          @click="switchTab(t.key)"
        >
          {{ t.title }}
        </button>
      </div>

      <ul v-if="store.items.length > 0" class="list">
        <NoticeItem
          v-for="it in store.items"
          :key="it.notification_id"
          :item="it"
          @activated="open = false"
        />
      </ul>
      <EmptyState v-else title="暂无通知" />

      <div class="push-row">
        <label class="push-toggle">
          <input
            type="checkbox"
            :checked="store.pushEnabled"
            @change="onTogglePush"
          />
          开启 Web Push 推送
        </label>
        <p v-if="!store.pushEnabled" class="push-hint">站内通知仍会保留</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.bell-wrap {
  margin-top: auto;
  position: relative;
}
.notice-bell {
  width: 100%;
  position: relative;
  border: 1px solid var(--anneal);
  background: var(--surface-paper);
  color: var(--anneal);
  border-radius: var(--radius-sm);
  padding: 8px;
  cursor: pointer;
}
.badge {
  position: absolute;
  top: -6px;
  right: -6px;
  background: var(--accent);
  color: var(--whiteheat);
  border-radius: var(--radius-full);
  padding: 0 6px;
  font-size: var(--text-xs);
}
.panel {
  position: absolute;
  bottom: 44px;
  left: 0;
  width: 320px;
  max-height: 60vh;
  overflow: auto;
  background: var(--surface-paper);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-elev-2);
  z-index: 30;
}
.tabs {
  display: flex;
  border-bottom: 1px solid var(--color-border);
}
.tab {
  flex: 1;
  padding: 8px 0;
  background: none;
  border: none;
  border-bottom: 2px solid transparent;
  color: var(--text-secondary);
  cursor: pointer;
  font-size: var(--text-xs);
}
.tab.active {
  color: var(--accent-strong);
  border-bottom-color: var(--accent-strong);
  font-weight: 600;
}
.list {
  margin: 0;
  padding: 0;
}
.push-row {
  padding: 10px 12px;
  border-top: 1px solid var(--color-border);
}
.push-toggle {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--text-xs);
  color: var(--text-primary);
  cursor: pointer;
}
.push-hint {
  margin: 4px 0 0;
  color: var(--text-faint);
  font-size: var(--text-xs);
}
</style>
