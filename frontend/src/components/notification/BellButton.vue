<script setup lang="ts">
// 顶栏铃铛（T-095）：unread_count 角标（≤99 原数、>99 显 99+）、点击下拉最近条目；
// 下拉内 tab 过滤（unread|read|all，非独立路由 B4）、列表逐条已读（B19 无 read-all）、
// 空态 EmptyState「暂无通知」、push 开关入口（关断提示「站内通知仍会保留」）。
// 走时台化：rail-foot 小尺寸铃签——圆钮（radius-pill + hairline 边）+ 黄铜实底徽点；
// 下拉面板=.k-card 薄牌（tabs + 刻线列表 + push 字段行）。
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
      通知<span v-if="badgeLabel(store.unreadCount)" class="badge">{{ badgeLabel(store.unreadCount) }}</span>
    </button>

    <div v-if="open" class="panel k-card" role="dialog" aria-label="通知">
      <div class="tabs">
        <button
          v-for="t in TABS"
          :key="t.key"
          type="button"
          :class="{ active: store.statusTab === t.key }"
          class="tab"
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
            :checked="store.pushEnabled"
            type="checkbox"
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
  position: relative;
}

/* 铃签圆钮：小尺寸 pill 钮；hover 描边黄铜化（另有底色/墨色联动，非唯一反馈） */
.notice-bell {
  width: 100%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  padding: var(--space-1) var(--space-3);
  background: var(--c-surface);
  color: var(--c-ink-2);
  border: 1px solid var(--c-hairline);
  border-radius: var(--radius-pill);
  font-size: var(--text-xs);
  cursor: pointer;
  transition: border-color var(--dur-1) var(--ease-soft), background-color var(--dur-1) var(--ease-soft),
    color var(--dur-1) var(--ease-soft), box-shadow var(--dur-1) var(--ease-soft);
}

.notice-bell:hover {
  border-color: rgba(149, 112, 31, 0.55);
  background: var(--c-plate);
  color: var(--c-ink);
  box-shadow: var(--shadow-plate);
}

/* 未读数徽点：黄铜实底 pill（badge-dot 风格，5px 素字间距走 mono） */
.badge {
  min-width: 20px;
  padding: 1px 8px;
  border-radius: var(--radius-pill);
  background: var(--c-primary);
  color: var(--c-surface);
  font-family: var(--font-num);
  font-variant-numeric: tabular-nums;
  font-size: var(--text-xs);
  line-height: 1.6;
  text-align: center;
}

/* 下拉薄牌：悬于铃签上方，凸出院内（rail-foot 拉手） */
.panel {
  position: absolute;
  bottom: calc(100% + var(--space-2));
  left: 0;
  width: 320px;
  max-height: 60vh;
  overflow: auto;
  padding: var(--space-3);
  z-index: 30;
}

.panel .tabs button {
  flex: 1;
}

.list {
  margin: 0;
  padding: 0;
}

.push-row {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  padding-top: var(--space-2);
  margin-top: var(--space-2);
  border-top: 1px solid var(--c-hairline);
}

.push-toggle {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-xs);
  color: var(--c-ink);
  cursor: pointer;
}

.push-hint {
  margin: 0;
  color: var(--c-ink-2);
  font-size: var(--text-xs);
}
</style>
