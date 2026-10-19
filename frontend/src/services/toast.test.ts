// toast 队列单测（T-012 验收 3：去重生效；规则 4：右上 3s 由队列计时驱动）。
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { createToastQueue } from "./toast";

beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
});

it("push 入队，3s 自动消失", () => {
  const q = createToastQueue();
  q.push({ type: "error", message: "出错了，请重试；已记录", code: "INTERNAL_ERROR" });
  expect(q.toasts.value).toHaveLength(1);
  vi.advanceTimersByTime(2999);
  expect(q.toasts.value).toHaveLength(1);
  vi.advanceTimersByTime(1);
  expect(q.toasts.value).toHaveLength(0);
});

it("同码去重：同 code 不叠加且重置计时；不同码并存", () => {
  const q = createToastQueue();
  q.push({ type: "error", message: "AI 暂不可用", code: "AI_UNAVAILABLE" });
  q.push({ type: "error", message: "AI 暂不可用", code: "AI_UNAVAILABLE" });
  expect(q.toasts.value).toHaveLength(1);
  // 第二次 push 重置了 3s 计时：距第一次已 2.9s+push 时点仍存活
  vi.advanceTimersByTime(2500);
  expect(q.toasts.value).toHaveLength(1);
  q.push({ type: "error", message: "出错了", code: "INTERNAL_ERROR" });
  expect(q.toasts.value).toHaveLength(2);
});

it("无 code 时按 message 去重", () => {
  const q = createToastQueue();
  q.push({ type: "info", message: "通知功能待通知域接入" });
  q.push({ type: "info", message: "通知功能待通知域接入" });
  expect(q.toasts.value).toHaveLength(1);
});
