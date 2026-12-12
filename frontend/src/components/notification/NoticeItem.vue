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
        <span class="title-row">
          <span class="title">{{ item.title }}</span>
          <span v-if="item.biz_ref?.type" class="chip biz-type">{{ item.biz_ref?.type }}</span>
        </span>
        <span class="body">{{ item.body }}</span>
      </span>
      <time class="time">{{ timeText }}</time>
    </button>
  </li>
</template>

<style scoped>
/* 通知行：hairline 刻线分隔 + mono 时间列 + 宋体标题 + biz_ref 类型 chip；
   未读=金缘左 3px（inset 零位移）+ 金染圆点，已读整行降显 */
.notice-item {
  list-style: none;
  border-bottom: 1px solid var(--hairline);
}

.notice-item:last-child {
  border-bottom: none;
}

.notice-item:not(.muted) {
  box-shadow: inset 3px 0 0 var(--accent);
}

.row {
  width: 100%;
  display: flex;
  align-items: center;
  gap: var(--s2);
  padding: var(--s2) var(--s3);
  background: transparent;
  border: none;
  text-align: left;
  cursor: pointer;
  transition: background-color var(--t-fast) var(--ease-soft);
}

.row:hover {
  background: var(--surface-2);
}

/* 未读圆点：金染（与金缘同族形状编码） */
.dot {
  width: 7px;
  height: 7px;
  border-radius: 999px;
  background: var(--accent);
  flex: none;
}

.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.title-row {
  display: flex;
  align-items: baseline;
  gap: var(--s2);
  min-width: 0;
}

/* 宋体标题 */
.title {
  font-family: var(--body);
  font-weight: 700;
  color: var(--ink);
  font-size: var(--fs-small);
}

/* biz_ref 类型 chip：mono 编码签条（目录编号语言） */
.biz-type {
  text-transform: uppercase;
}

.body {
  color: var(--muted);
  font-family: var(--body);
  font-size: var(--fs-label);
}

/* 到点读数：mono 时间列 */
.time {
  color: var(--muted);
  font-family: var(--mono);
  font-variant-numeric: tabular-nums;
  font-size: var(--fs-label);
  flex: none;
}

/* 已读降显 */
.muted {
  opacity: 0.6;
}
</style>
