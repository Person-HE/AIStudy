// 知识页状态机（T-035；frontend-design §3.4、interaction-spec §4）。
// 覆盖：库列表/新建（同名 409）/删除（confirm 两段）、三源上传（PDF 拖拽/粘贴笔记/贴链接、
// 20MB 与扩展名本地预检）、docs 列表、job 进度 2s 轮询至终态、expand（409 #47 提示）。
// 离线：上传/新建按钮禁用（navigator.onLine，AcceptedBy KbList/KbDetail 渲染层）。
import { reactive } from "vue";
import { apiDelete, apiGet, apiPost, apiPostForm } from "./api";
import { ERROR_CODES } from "./errors";

export interface KbItem {
  kb_id: number;
  name: string;
  description?: string;
  doc_count: number;
  point_count: number;
}

export interface DocItem {
  doc_id: number;
  type: "pdf" | "note" | "link" | "ai_generated";
  title: string;
  status: "parsing" | "ready" | "failed";
  error_code?: string;
}

export interface PointRow {
  kp_id: number;
  title: string;
  summary: string;
  order_index: number;
  lp_count: number;
}

export interface LpBrief {
  lp_id: number;
  title: string;
  est_minutes: number;
  status: string;
  mastery: number;
}

export interface KpDetail {
  kp_id: number;
  title: string;
  summary: string;
  points: LpBrief[];
}

export interface KbListDeps {
  get: (path: string, params?: Record<string, string | number>) => Promise<unknown>;
  post: (path: string, body?: unknown) => Promise<unknown>;
  postForm: (path: string, form: FormData) => Promise<unknown>;
  del: (path: string, body?: unknown) => Promise<unknown>;
  every: (fn: () => void, ms: number) => number;
  stop: (id: number) => void;
  toast: (message: string, code: string) => void;
  online: () => boolean;
}

const JOB_POLL_MS = 2000; // 任务规则 3：2s 轮询 GET /jobs/{job_id}

export const MAX_PDF_BYTES = 20 * 1024 * 1024; // 与后端 PDF_MAX_BYTES 同口径（AC-006-2 本地预检）

const defaultDeps: KbListDeps = {
  get: (path, params) => apiGet(path, params),
  post: (path, body) => apiPost(path, body),
  postForm: (path, form) => apiPostForm(path, form),
  del: (path, body) => apiDelete(path, body),
  every: (fn, ms) => window.setInterval(fn, ms),
  stop: (id) => window.clearInterval(id),
  toast: (message, code) =>
    window.dispatchEvent(new CustomEvent("app:toast", { detail: { type: "error", message, code } })),
  online: () => navigator.onLine,
};

export interface KbListState {
  kbs: KbItem[];
  loading: boolean;
  formError: string;
  creating: boolean;
}

export function createKbList(inject: KbListDeps = defaultDeps) {
  const deps = inject;
  const state = reactive<KbListState>({
    kbs: [],
    loading: false,
    formError: "",
    creating: false,
  });

  async function load(): Promise<void> {
    state.loading = true;
    try {
      const out = (await deps.get("/api/v1/kbs")) as { items: KbItem[] };
      state.kbs = out.items;
    } finally {
      state.loading = false;
    }
  }

  async function create(name: string, description: string): Promise<number | null> {
    state.formError = "";
    const nm = name.trim();
    if (!nm) {
      state.formError = "请输入知识库名称";
      return null;
    }
    state.creating = true;
    try {
      const out = (await deps.post("/api/v1/kbs", { name: nm, description: description || null })) as {
        kb_id: number;
      };
      await load(); // 刷新卡片计数（新建后立刻可见）
      return out.kb_id;
    } catch (e) {
      const err = e as { code?: string; message?: string };
      state.formError = (err.code && ERROR_CODES[err.code]) || err.message || "创建知识库失败";
      return null;
    } finally {
      state.creating = false;
    }
  }

  /** 规则 1：confirm 二次确认后 DELETE /kbs/{id} {confirm:true}；#39 缺确认由后端拦截。 */
  async function remove(kbId: number): Promise<boolean> {
    try {
      await deps.del(`/api/v1/kbs/${kbId}`, { confirm: true });
      state.kbs = state.kbs.filter((k) => k.kb_id !== kbId);
      return true;
    } catch (e) {
      const err = e as { code?: string; message?: string };
      deps.toast((err.code && ERROR_CODES[err.code]) || err.message || "删除失败", err.code ?? "INTERNAL_ERROR");
      return false;
    }
  }

  return { state, load, create, remove };
}

export interface KbDetailState {
  kbId: number;
  docs: DocItem[];
  points: PointRow[];
  loading: boolean;
  uploading: boolean; // 上传中（禁用上传按钮，避免重复提交）
  expandError: string; // 409 #47 等 expand 文案
  expandedKp: number | null;
  kpDetail: KpDetail | null;
}

export interface KbDetailDeps extends KbListDeps {
  router?: { push: (path: string) => void };
}

export function createKbDetail(kbId: number, inject: KbDetailDeps = defaultDeps) {
  const deps = inject;
  const state = reactive<KbDetailState>({
    kbId,
    docs: [],
    points: [],
    loading: false,
    uploading: false,
    expandError: "",
    expandedKp: null,
    kpDetail: null,
  });

  const pollers = new Map<number, number>();

  async function load(): Promise<void> {
    state.loading = true;
    try {
      const [docs, points] = await Promise.all([
        deps.get(`/api/v1/kbs/${kbId}/docs`) as Promise<{ items: DocItem[] }>,
        deps.get(`/api/v1/kbs/${kbId}/points`) as Promise<{ items: PointRow[] }>,
      ]);
      state.docs = docs.items;
      state.points = points.items;
    } finally {
      state.loading = false;
    }
  }

  /** 规则 3：job 进度 2s 轮询至终态（parse/expand 复用）；终态刷新 docs+points。 */
  function pollJob(jobId: number): void {
    if (pollers.has(jobId)) return;
    const handle = deps.every(async () => {
      let job: { status?: string; error_code?: string | null };
      try {
        job = (await deps.get(`/api/v1/jobs/${jobId}`)) as { status?: string; error_code?: string | null };
      } catch {
        return; // 单次失败不停轮
      }
      if (job.status === "done" || job.status === "failed") {
        deps.stop(pollers.get(jobId) as number);
        pollers.delete(jobId);
        await load();
        if (job.status === "failed") {
          const msg = (job.error_code && ERROR_CODES[job.error_code]) || "生成失败，可重试";
          deps.toast(msg, job.error_code ?? "INTERNAL_ERROR");
        }
      }
    }, JOB_POLL_MS);
    pollers.set(jobId, handle);
  }

  function stopAll(): void {
    for (const id of [...pollers.values()]) deps.stop(id);
    pollers.clear();
  }

  /** 规则 2：三源上传。PDF：扩展名+大小本地预检（AC-006-2 提前提示）；note/link：契约体直发。 */
  async function upload(source: { file: File } | { note: string } | { link: string }): Promise<boolean> {
    state.uploading = true;
    try {
      let out: { job_id: number };
      if ("file" in source) {
        const f = source.file;
        if (!f.name.toLowerCase().endsWith(".pdf")) {
          state.expandError = ERROR_CODES.UNSUPPORTED_FILE_TYPE;
          return false;
        }
        if (f.size > MAX_PDF_BYTES) {
          state.expandError = ERROR_CODES.FILE_TOO_LARGE;
          return false;
        }
        const form = new FormData();
        form.append("file", f);
        out = (await deps.postForm(`/api/v1/kbs/${kbId}/docs`, form)) as { job_id: number };
      } else if ("note" in source) {
        out = (await deps.post(`/api/v1/kbs/${kbId}/docs`, { type: "note", content: source.note })) as {
          job_id: number;
        };
      } else {
        out = (await deps.post(`/api/v1/kbs/${kbId}/docs`, { type: "link", url: source.link })) as {
          job_id: number;
        };
      }
      state.expandError = "";
      await load();
      if (out.job_id > 0) {
        pollJob(out.job_id); // parse job 轮询（pdf/link；完成后自动接续 expand）
      } else {
        await expand(); // note 即时 ready：后端已自动入队 expand，经 409 复用 job_id 接管轮询
      }
      return true;
    } catch (e) {
      const err = e as { code?: string; message?: string };
      state.expandError = (err.code && ERROR_CODES[err.code]) || err.message || "上传失败";
      return false;
    } finally {
      state.uploading = false;
    }
  }

  /** docs failed 重试：link 以 row.file_path 重建 job（flows §4 重试=再 POST docs）；pdf 提示重新上传。 */
  async function retryDoc(doc: DocItem): Promise<boolean> {
    if (doc.type === "link") return upload({ link: (doc as unknown as { file_path?: string }).file_path ?? "" });
    if (doc.type === "pdf") {
      state.expandError = "PDF 解析失败，请重新上传该文件";
      return false;
    }
    return false;
  }

  /** expand 按钮：409 #47 → 复用 details.job_id 继续轮询（任务已在跑，不丢进度）；
   *  其余错误 → state.expandError 文案，不误报成其他失败。 */
  async function expand(): Promise<boolean> {
    state.expandError = "";
    try {
      const out = (await deps.post(`/api/v1/kbs/${kbId}/expand`, { scope: "kb" })) as { job_id: number };
      pollJob(out.job_id);
      return true;
    } catch (e) {
      const err = e as { code?: string; message?: string; details?: Record<string, unknown> };
      if (err.code === "EXPAND_IN_PROGRESS") {
        const jid = Number(err.details?.job_id ?? 0);
        if (jid > 0) {
          pollJob(jid);
          return true;
        }
      }
      state.expandError = (err.code && ERROR_CODES[err.code]) || err.message || "扩写失败";
      return false;
    }
  }

  async function openKp(kpId: number): Promise<void> {
    state.expandedKp = kpId;
    state.kpDetail = null;
    try {
      state.kpDetail = (await deps.get(`/api/v1/kbs/${kbId}/points/${kpId}`)) as KpDetail;
    } catch {
      state.kpDetail = null; // 展开失败保空（不覆盖 kp 行）
    }
  }

  return { state, load, upload, retryDoc, expand, openKp, pollJob, stopAll };
}
