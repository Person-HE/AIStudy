// 文档编辑器服务（2026-12-04 需求② · KB 同款编辑预览）：
// GET /kbs/{kbId}/docs/{docId}/content → 正文+乐观锁锚 version；
// PUT 同路径 {content, expected_version} → 200 新版本 / 409 DOC_CONTENT_CONFLICT
// （外部已改动 → conflict=true，前端提示重载）；离线保存禁用（页面消费 session.offline）。
import { reactive } from "vue";
import { apiGet, apiPut } from "./api";

export interface DocContent {
  doc_id: number;
  kb_id: number;
  type: string;
  title: string;
  status: string;
  content: string | null;
  version: string;
}

export interface SaveResult {
  ok: boolean;
  conflict: boolean;
  version?: string;
}

export type EditorView = "edit" | "split" | "preview";

export const EDITABLE_TYPES = ["note", "ai_generated"];

export function isEditable(type: string): boolean {
  return EDITABLE_TYPES.includes(type);
}

export interface DocEditorDeps {
  get: (path: string) => Promise<unknown>;
  put: (path: string, body?: unknown) => Promise<unknown>;
}

const defaultDeps: DocEditorDeps = {
  get: (path) => apiGet(path),
  put: (path, body) => apiPut(path, body),
};

export interface DocEditorState {
  loading: boolean;
  saving: boolean;
  errorCode: string;
  conflict: boolean;
  dirty: boolean;
  view: EditorView;
  doc: DocContent | null;
  content: string;
  version: string;
}

export function createDocEditor(inject: DocEditorDeps = defaultDeps): {
  state: DocEditorState;
  load: (kbId: number, docId: number) => Promise<void>;
  reload: (kbId: number, docId: number) => Promise<void>;
  save: (kbId: number, docId: number) => Promise<SaveResult | null>;
  setView: (v: EditorView) => void;
  setContent: (v: string) => void;
  clear: () => void;
} {
  const deps = inject;
  const state = reactive<DocEditorState>({
    loading: false,
    saving: false,
    errorCode: "",
    conflict: false,
    dirty: false,
    view: "split",
    doc: null,
    content: "",
    version: "",
  });

  async function load(kbId: number, docId: number): Promise<void> {
    state.loading = true;
    state.errorCode = "";
    state.conflict = false;
    try {
      const doc = (await deps.get(`/api/v1/kbs/${kbId}/docs/${docId}/content`)) as DocContent;
      state.doc = doc;
      state.content = doc.content ?? "";
      state.version = doc.version;
      state.dirty = false;
      state.view = isEditable(doc.type) ? "split" : "preview";
    } catch (e) {
      state.errorCode = (e as { code?: string }).code || "NETWORK_OFFLINE";
      state.doc = null; // 零假数据
    } finally {
      state.loading = false;
    }
  }

  async function reload(kbId: number, docId: number): Promise<void> {
    await load(kbId, docId); // 冲突后重载 = 丢弃本地改动的显式动作
  }

  async function save(kbId: number, docId: number): Promise<SaveResult | null> {
    if (!state.dirty) return null;
    state.saving = true;
    state.errorCode = "";
    try {
      const out = (await deps.put(`/api/v1/kbs/${kbId}/docs/${docId}/content`, {
        content: state.content,
        expected_version: state.version,
      })) as DocContent;
      state.version = out.version;
      state.dirty = false;
      state.conflict = false;
      return { ok: true, conflict: false, version: out.version };
    } catch (e) {
      const code = (e as { code?: string }).code || "NETWORK_OFFLINE";
      if (code === "DOC_CONTENT_CONFLICT") {
        state.conflict = true; // 外部已改动：横幅提示，不覆盖用户编辑区
        return { ok: false, conflict: true };
      }
      state.errorCode = code;
      return { ok: false, conflict: false };
    } finally {
      state.saving = false;
    }
  }

  function setView(v: EditorView): void {
    state.view = v;
  }

  function setContent(v: string): void {
    state.content = v;
    state.dirty = true;
    state.conflict = false;
  }

  function clear(): void {
    state.doc = null;
    state.content = "";
    state.version = "";
    state.dirty = false;
    state.conflict = false;
    state.errorCode = "";
    state.view = "split";
  }

  return { state, load, reload, save, setView, setContent, clear };
}
