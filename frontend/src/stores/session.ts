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

// 契约 §9 GET /monitoring/status 响应（T-083；前端 App 启动取一次缓存，不轮询）
export interface MonitoringConfig {
  last_event_at: string | null;
  thresholds: { idle_ms: number; strong_ms: number };
  hint_cooldown_ms: number;
  adjustable: false;
}

// 契约 §9 focus 响应的 overlay 挂载态（T-085；intervention_id=B27③ 契约回改字段）
export interface FocusOverlayState {
  kind: "popup" | "minigame";
  text: string;
  interventionId: number;
  game?: { game_type: "quiz_fruit" | "match"; payload: unknown };
}

const LS_KEY = "last_lp_id";

export const useSessionStore = defineStore("session", () => {
  const me = ref<MeInfo | null>(null);
  const offline = ref(!navigator.onLine);
  // AI 降级位（T-012 规则 2）：AI_UNAVAILABLE 由各域置位，ErrorBanner 消费
  const aiDegraded = ref(false);
  const lastLpId = ref<number | null>(readLastLp());

  // —— 监测参数（T-083：只读下发取一次缓存；R8 adjustable=false，无设置 UI）——
  const monitoring = ref<MonitoringConfig | null>(null);
  const monitoringLoaded = ref(false);

  // —— 失焦介入 UI 态（T-085；FocusToast/FocusOverlay 全局组件消费）——
  const focusToastText = ref<string | null>(null);
  const focusOverlay = ref<FocusOverlayState | null>(null);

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

  async function ensureMonitoring(): Promise<MonitoringConfig | null> {
    if (monitoringLoaded.value) return monitoring.value;
    try {
      monitoring.value = await apiGet<MonitoringConfig>("/api/v1/monitoring/status");
      offline.value = false;
    } catch {
      // 离线：参数缓存为空（watchdog 以本地兜底；回网由下次调用补拉）
    }
    monitoringLoaded.value = true;
    return monitoring.value;
  }

  function showFocusToast(text: string) {
    focusToastText.value = text;
  }

  function clearFocusToast() {
    focusToastText.value = null;
  }

  function showFocusOverlay(payload: FocusOverlayState) {
    focusOverlay.value = payload;
  }

  function clearFocusOverlay() {
    focusOverlay.value = null;
  }

  return {
    me,
    offline,
    aiDegraded,
    lastLpId,
    setLastLp,
    loadMe,
    monitoring,
    ensureMonitoring,
    focusToastText,
    focusOverlay,
    showFocusToast,
    clearFocusToast,
    showFocusOverlay,
    clearFocusOverlay,
  };
});
