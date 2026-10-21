// 通知 store（T-095）：铃铛角标 unread_count、下拉列表 fetchRecent（60s 轮询+操作即时刷新）、
// 逐条已读（B19 无 read-all 端点）、biz_ref 路由解析（review→/review、media→/learn/{id}、
// decompose→/plan，B4 修正）、push 开关（settings API T-001，关断提示由 BellButton 承担）。
import { defineStore } from "pinia";
import { computed, ref } from "vue";
import { apiGet, apiPost, apiPut } from "../services/api";

export type NoticeStatusTab = "unread" | "read" | "all";

export interface NoticeBizRef {
  type: string;
  id: number;
}

export interface NoticeItemView {
  notification_id: number;
  channel: "inapp" | "webpush";
  title: string;
  body: string;
  status: "unread" | "read" | "pushed" | "failed";
  biz_ref?: NoticeBizRef | null;
  created_at: string;
}

interface NotificationsOut {
  items: NoticeItemView[];
  unread_count: number;
}

interface SettingsOut {
  items: { key: string; value: string }[];
}

/** biz_ref → 前端路由（T-095 rule 2；frontend §2，B4：decompose→/plan）。可解析失败→null（仅标记已读）。 */
export function routeFor(bizRef?: NoticeBizRef | null): string | null {
  if (!bizRef || !bizRef.type) return null;
  if (bizRef.type === "review") return "/review";
  if (bizRef.type === "media") return `/learn/${bizRef.id}`;
  if (bizRef.type === "decompose") return "/plan";
  return null;
}

/** 角标文案：0 → null（不挂角标）；>99 → 99+（T-095 rule 1）。 */
export function badgeLabel(count: number): string | null {
  if (count <= 0) return null;
  if (count > 99) return "99+";
  return String(count);
}

export const useNoticeStore = defineStore("notice", () => {
  const unreadCount = ref(0);
  const items = ref<NoticeItemView[]>([]);
  const statusTab = ref<NoticeStatusTab>("unread");
  const pushEnabled = ref(false);
  const pushLoaded = ref(false);

  async function loadRecent(): Promise<void> {
    const res = await apiGet<NotificationsOut>("/api/v1/notifications", {
      status: statusTab.value,
    });
    items.value = res.items;
    unreadCount.value = res.unread_count;
  }

  /** 逐条已读（B19：无 read-all 端点）；读后即时刷新（rule 1「刚操作即时刷新」）。 */
  async function markRead(notificationId: number): Promise<void> {
    await apiPost(`/api/v1/notifications/${notificationId}/read`);
    await loadRecent();
  }

  async function loadPushEnabled(): Promise<void> {
    const res = await apiGet<SettingsOut>("/api/v1/settings");
    const row = res.items.find((it) => it.key === "push_enabled");
    pushEnabled.value = row?.value === "1"; // 缺行=关（未显式开启即不开，与 webpush 闸同口径）
    pushLoaded.value = true;
  }

  async function setPushEnabled(on: boolean): Promise<void> {
    await apiPut("/api/v1/settings/push_enabled", { value: on ? "1" : "0" });
    pushEnabled.value = on;
  }

  const hasUnread = computed(() => unreadCount.value > 0);

  let pollTimer: ReturnType<typeof setInterval> | null = null;
  function startPolling(): void {
    if (pollTimer !== null) return; // 幂等：重复挂载不叠计时器
    void loadRecent();
    void loadPushEnabled();
    pollTimer = setInterval(() => {
      void loadRecent(); // rule 1：60s 轮询（失败静默留旧数据，下一轮再试）
    }, 60_000);
  }
  function stopPolling(): void {
    if (pollTimer !== null) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  return {
    unreadCount,
    hasUnread,
    items,
    statusTab,
    pushEnabled,
    pushLoaded,
    loadRecent,
    markRead,
    loadPushEnabled,
    setPushEnabled,
    startPolling,
    stopPolling,
  };
});
