// 文档编辑器服务单测（2026-12-04 需求②）：load 写入/失败清态（零假数据）、save 乐观锁
// （成功 bump version/409 冲突置 conflict/其它错误码）、dirty/setView/clear、可编辑类型面。
import { beforeAll, expect, it, vi } from "vitest";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
  Object.defineProperty(globalThis, "navigator", {
    value: { get onLine() { return true; } },
    configurable: true,
  });
  globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} } as never;
});

type Mod = typeof import("./docEditor");

let mod: Mod;

const DOC: import("./docEditor").DocContent = {
  doc_id: 7,
  kb_id: 1,
  type: "note",
  title: "函数笔记",
  status: "ready",
  content: "原始正文",
  version: "2026-12-04T00:00:00Z",
};

beforeAll(async () => {
  mod = await import("./docEditor");
});

it("load：正文与版本写入 + 可编辑类型默认分屏", async () => {
  const get = vi.fn(async () => DOC);
  const ed = mod.createDocEditor({ get, put: vi.fn() });
  await ed.load(1, 7);
  expect(ed.state.doc?.title).toBe("函数笔记");
  expect(ed.state.content).toBe("原始正文");
  expect(ed.state.version).toBe("2026-12-04T00:00:00Z");
  expect(ed.state.view).toBe("split");
  expect(ed.state.dirty).toBe(false);
});

it("load 失败：置错误码并清 doc（零假数据）", async () => {
  const ed = mod.createDocEditor({
    get: vi.fn(async () => {
      throw Object.assign(new Error("x"), { code: "RESOURCE_NOT_FOUND" });
    }),
    put: vi.fn(),
  });
  await ed.load(1, 999);
  expect(ed.state.errorCode).toBe("RESOURCE_NOT_FOUND");
  expect(ed.state.doc).toBeNull();
});

it("setContent：置 dirty + 清冲突；save 成功 bump version 清 dirty", async () => {
  const put = vi.fn(async () => ({ ...DOC, content: "新正文", version: "V2" }));
  const ed = mod.createDocEditor({ get: vi.fn(async () => DOC), put });
  await ed.load(1, 7);
  ed.setContent("新正文");
  expect(ed.state.dirty).toBe(true);
  const out = await ed.save(1, 7);
  expect(out).toEqual({ ok: true, conflict: false, version: "V2" });
  expect(put).toHaveBeenCalledWith("/api/v1/kbs/1/docs/7/content", {
    content: "新正文",
    expected_version: "2026-12-04T00:00:00Z",
  });
  expect(ed.state.dirty).toBe(false);
  expect(ed.state.version).toBe("V2");
});

it("save：409 冲突 → conflict=true 且不覆盖编辑区（乐观锁面）", async () => {
  const ed = mod.createDocEditor({
    get: vi.fn(async () => DOC),
    put: vi.fn(async () => {
      throw Object.assign(new Error("x"), { code: "DOC_CONTENT_CONFLICT" });
    }),
  });
  await ed.load(1, 7);
  ed.setContent("本地改动");
  const out = await ed.save(1, 7);
  expect(out).toEqual({ ok: false, conflict: true });
  expect(ed.state.conflict).toBe(true);
  expect(ed.state.content).toBe("本地改动"); // 不覆盖
  expect(ed.state.version).toBe("2026-12-04T00:00:00Z"); // 版本未 bump
});

it("save 其它错误码：errorCode 面且非冲突", async () => {
  const ed = mod.createDocEditor({
    get: vi.fn(async () => DOC),
    put: vi.fn(async () => {
      throw Object.assign(new Error("x"), { code: "NETWORK_OFFLINE" });
    }),
  });
  await ed.load(1, 7);
  ed.setContent("x");
  const out = await ed.save(1, 7);
  expect(out).toEqual({ ok: false, conflict: false });
  expect(ed.state.errorCode).toBe("NETWORK_OFFLINE");
});

it("save 未改动返回 null（无谓写面）", async () => {
  const put = vi.fn();
  const ed = mod.createDocEditor({ get: vi.fn(async () => DOC), put });
  await ed.load(1, 7);
  expect(await ed.save(1, 7)).toBeNull();
  expect(put).not.toHaveBeenCalled();
});

it("isEditable：note/ai_generated 可编辑；pdf/link 只读", () => {
  expect(mod.isEditable("note")).toBe(true);
  expect(mod.isEditable("ai_generated")).toBe(true);
  expect(mod.isEditable("pdf")).toBe(false);
  expect(mod.isEditable("link")).toBe(false);
});

it("clear：全量复位", async () => {
  const ed = mod.createDocEditor({ get: vi.fn(async () => DOC), put: vi.fn() });
  await ed.load(1, 7);
  ed.setContent("x");
  ed.clear();
  expect(ed.state.doc).toBeNull();
  expect(ed.state.dirty).toBe(false);
  expect(ed.state.view).toBe("split");
});
