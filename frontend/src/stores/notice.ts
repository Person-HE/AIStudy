// 通知 store（T-010 规则 4）：unread_count 占位，真实拉取/订阅在通知域（T-106）接入。
import { defineStore } from "pinia";
import { ref } from "vue";

export const useNoticeStore = defineStore("notice", () => {
  const unreadCount = ref(0);
  return { unreadCount };
});
