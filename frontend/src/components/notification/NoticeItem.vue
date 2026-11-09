<script setup lang="ts">
// 通知列表项（T-095 rule 2）：title/body/time + biz_ref 点击跳路由并标记已读；
// biz_ref 可解析失败（无路由，如督学提醒）仅标记已读不导航。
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
  // UTC ISO → 上海本地呈现（无日期库依赖）
  const sh = new Date(t.getTime() + 8 * 3600_000);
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
  <li class="notice-item" :class="{ muted: !unreadLike }">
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
  border-bottom: 1px solid var(--color-border);
}
.notice-item:last-child {
  border-bottom: none;
}
.row {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  background: var(--surface-paper);
  border: none;
  text-align: left;
  cursor: pointer;
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: var(--radius-full);
  background: var(--accent);
  flex: none;
}
.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.title {
  font-weight: 600;
  color: var(--text-primary);
  font-size: var(--text-sm);
}
.body {
  color: var(--text-secondary);
  font-size: var(--text-xs);
}
.muted .title,
.muted .body {
  color: var(--text-faint);
}
.time {
  color: var(--text-faint);
  font-size: var(--text-xs);
  flex: none;
}
</style>
