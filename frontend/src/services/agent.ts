// 智能体影子提案服务（S2）：GET /agent/proposals?limit 接线。
// 影子模式语义：提案只记录不执行（executed 恒 0 直至 S4/S5 放权）——本服务只读展示，
// 无任何写操作；文案不出现排名/超越/压力类词汇。
import { reactive } from "vue";
import { apiGet, apiPost } from "./api";

export interface ProposalItem {
  id: number;
  autonomy_level: "auto" | "confirm" | "forbidden";
  key_name: string;
  old_value: string | null;
  new_value: string | null;
  reason: string;
  trigger_state: string | null;
  executed: boolean;
  created_at: string;
}

export interface ProposalsBody {
  items: ProposalItem[];
  total: number;
}

export interface ConfirmResult {
  id: number;
  executed: boolean;
  idempotent: boolean;
}

export interface AgentDeps {
  get: (path: string, params?: Record<string, string | number>) => Promise<unknown>;
  post: (path: string, body?: unknown) => Promise<unknown>;
}

const defaultDeps: AgentDeps = {
  get: (path, params) => apiGet(path, params),
  post: (path, body) => apiPost(path, body),
};

export interface AgentPanelState {
  loading: boolean;
  errorCode: string;
  proposals: ProposalsBody | null;
}

/** 提案 key_name → 展示标签（action=动作类；policy=B 轨调参登记；tool=工具执行）。 */
export function proposalLabel(keyName: string): string {
  if (keyName === "action:suggest_companion") return "陪伴话术";
  if (keyName === "action:suggest_break") return "休息建议";
  if (keyName === "policy:HINT_COOLDOWN_MS") return "提示冷却（B 轨登记）";
  if (keyName === "tool:seed_recheck_pool") return "复检池化";
  return keyName;
}

export function createAgentPanel(inject: AgentDeps = defaultDeps) {
  const deps = inject;
  const state = reactive<AgentPanelState>({
    loading: false,
    errorCode: "",
    proposals: null,
  });

  async function load(limit: number = 10): Promise<void> {
    state.loading = true;
    state.errorCode = "";
    try {
      state.proposals = (await deps.get("/api/v1/agent/proposals", { limit })) as ProposalsBody;
    } catch (e) {
      const err = e as { code?: string };
      state.errorCode = err.code || "NETWORK_OFFLINE";
      state.proposals = null; // 零假数据
    } finally {
      state.loading = false;
    }
  }

  /** 确认档提案确认执行（confirm_ok 显式 true；幂等由服务端承担）；成功后重拉列表。 */
  async function confirm(id: number): Promise<ConfirmResult | null> {
    state.errorCode = "";
    try {
      const out = (await deps.post(`/api/v1/agent/proposals/${id}/confirm`, {
        confirm_ok: true,
      })) as ConfirmResult;
      await load(); // 定向刷新提案台账（executed 徽标更新）
      return out;
    } catch (e) {
      const err = e as { code?: string };
      state.errorCode = err.code || "NETWORK_OFFLINE";
      return null;
    }
  }

  return { state, load, confirm };
}
