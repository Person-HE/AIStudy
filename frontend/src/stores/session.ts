// 会话 store（T-010 规则 4；frontend-design §5 stores/session）：/me、离线态、last_lp_id 恢复位。
// last_lp_id 仅此一个恢复值，进入 /learn/:lpId 时写入 localStorage（AC-002-2；D5 持久化）。
import { defineStore } from "pinia";
import { ref } from "vue";
import { apiGet } from "../services/api";

// 契约 §1 GET /me 响应体（user_id/nickname/level/created_at），非 {id} 形态。
export interface MeInfo {
  user_id: number;
  nickname: string;
  level: number;
  created_at: string;
}

const LS_KEY = "last_lp_id";

export const useSessionStore = defineStore("session", () => {
  const me = ref<MeInfo | null>(null);
  const offline = ref(!navigator.onLine);
  // AI 降级位（T-012 规则 2）：AI_UNAVAILABLE 由各域置位，ErrorBanner 消费
  const aiDegraded = ref(false);
  const lastLpId = ref<number | null>(readLastLp());

  function readLastLp(): number | null {
    const v = localStorage.getItem(LS_KEY);
    const n = v ? Number(v) : NaN;
    return Number.isFinite(n) ? n : null;
  }

  function setLastLp(id: number) {
    lastLpId.value = id;
    localStorage.setItem(LS_KEY, String(id));
  }

  async function loadMe() {
    if (!navigator.onLine) {
      offline.value = true;
      return;
    }
    try {
      me.value = await apiGet<MeInfo>("/api/v1/me");
      offline.value = false;
    } catch {
      offline.value = true;
    }
  }

  return { me, offline, aiDegraded, lastLpId, setLastLp, loadMe };
});
