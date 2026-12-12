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

/* 罗盘右侧铃铛位：纸 chip 钮（min-height 44px 触控目标；hover 染色非唯一反馈） */
.notice-bell {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--s2);
  min-height: 44px;
  padding: 0 var(--s3);
  background: var(--surface-2);
  color: var(--ink);
  border: 1px solid var(--hairline);
  border-radius: var(--r-chip);
  font: 600 var(--fs-label) / 1 var(--mono);
  letter-spacing: 0.08em;
  cursor: pointer;
  transition: background-color var(--t-fast) var(--ease-soft);
}

.notice-bell:hover {
  background: var(--line);
}

/* 未读数：蜡封朱红小圆签（形状+数字双编码） */
.badge {
  min-width: 20px;
  padding: 2px 6px;
  border-radius: 999px;
  background: var(--seal);
  color: var(--surface);
  font-family: var(--mono);
  font-variant-numeric: tabular-nums;
  font-size: var(--fs-label);
  line-height: 1.4;
  text-align: center;
}

/* 下拉薄牌：纸面 .k-card 材质，凸出罗盘（rail-foot 拉手） */
.panel {
  position: absolute;
  bottom: calc(100% + var(--s2));
  left: 0;
  width: 320px;
  max-height: 60vh;
  overflow: auto;
  padding: var(--s3);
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
  gap: var(--s1);
  padding-top: var(--s2);
  margin-top: var(--s2);
  border-top: 1px solid var(--hairline);
}

.push-toggle {
  display: flex;
  align-items: center;
  gap: var(--s2);
  font: 500 var(--fs-small) / 1.5 var(--display);
  color: var(--ink);
  cursor: pointer;
}

.push-hint {
  margin: 0;
  color: var(--muted);
  font-size: var(--fs-label);
}
</style>
