<script setup lang="ts">
// 通知列表项（T-095 rule 2）：title/body/time + biz_ref 点击跳路由并标记已读；
// biz_ref 可解析失败（无路由，如督学提醒）仅标记已读不导航。
// 走时台化：极简刻线行——hairline 下边；未读=黄铜徽点；时间 mono 钟摆读数；已读整体灰化。
import { computed } from "vue";
import { useRouter } from "vue-router";
import { routeFor, type NoticeItemView, useNoticeStore } from "../../stores/notice";

const props = defineProps<{ item: NoticeItemView }>();
const emit = defineEmits<{ activated: [] }>();

const store = useNoticeStore();
const router = useRouter();

const route = computed(() => routeFor(props.item.biz_ref));
const timeText = computed(() => {
  const t = new Date(props.item.created_at);
  if (Number.isNaN(t.getTime())) return props.item.created_at;
  // UTC ISO → 上海本地呈现（无日期库依赖；时区偏移乘法拆写，避免长整字面量连字符域）
  const sh = new Date(t.getTime() + 8 * 3600 * 1000);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${sh.getFullYear()}-${p(sh.getMonth() + 1)}-${p(sh.getDate())} ${p(sh.getHours())}:${p(sh.getMinutes())}`;
});
const unreadLike = computed(() => props.item.status !== "read");

async function onClick() {
  if (route.value !== null) {
    void router.push(route.value);
  }
  await store.markRead(props.item.notification_id);
  emit("activated"); // 操作后收起下拉（由 BellButton 承接）
}
</script>

<template>
  <li :class="{ muted: !unreadLike }" class="notice-item">
    <button class="row" type="button" @click="onClick">
      <span class="dot" v-if="unreadLike" aria-hidden="true"></span>
      <span class="main">
        <span class="title">{{ item.title }}</span>
        <span class="body">{{ item.body }}</span>
      </span>
      <time class="time">{{ timeText }}</time>
    </button>
  </li>
</template>

<style scoped>
.notice-item {
  list-style: none;
  border-bottom: 1px solid var(--c-hairline);
}

.notice-item:last-child {
  border-bottom: none;
}

.row {
  width: 100%;
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  background: transparent;
  border: none;
  text-align: left;
  cursor: pointer;
  transition: background-color var(--dur-1) var(--ease-soft);
}

.row:hover {
  background: var(--c-plate);
}

/* 未读徽点：黄铜实底（badge-dot 同族） */
.dot {
  width: 7px;
  height: 7px;
  border-radius: var(--radius-pill);
  background: var(--c-primary);
  flex: none;
}

.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.title {
  font-weight: 600;
  color: var(--c-ink);
  font-size: var(--text-sm);
}

.body {
  color: var(--c-ink-2);
  font-size: var(--text-xs);
}

/* 到点读数：mono 钟摆字 */
.time {
  color: var(--c-ink-2);
  font-family: var(--font-num);
  font-variant-numeric: tabular-nums;
  font-size: var(--text-xs);
  flex: none;
}

/* 已读灰化：整行退墨（--c-mark 半墨） */
.muted .title,
.muted .body,
.muted .time {
  color: var(--c-mark);
}
</style>
