// 全局 toast 队列（T-012 规则 4；frontend §4）：右上、3s、同码去重。
// 逻辑与视图分离（SFC 由 ToastHost.vue 消费），供 node 环境单测直接断言队列行为。
import { ref, type Ref } from "vue";

export type ToastType = "error" | "info" | "success";

export interface ToastItem {
  id: number;
  type: ToastType;
  message: string;
  code?: string;
}

export interface ToastDetail {
  type: ToastType;
  message: string;
  code?: string;
}

const TOAST_TTL_MS = 3000; // 3s（任务规则 4；覆盖 T-010 壳层临时 4s 值）

export interface ToastQueue {
  toasts: Ref<ToastItem[]>;
  push(detail: ToastDetail): void;
  clear(): void;
}

export function createToastQueue(): ToastQueue {
  const toasts = ref<ToastItem[]>([]);
  let seq = 0;

  function push(detail: ToastDetail): void {
    // 同码去重：同 code（无 code 回落 message）已在屏上则不再叠加，重置其计时
    const key = detail.code ?? detail.message;
    const existing = toasts.value.find((t) => (t.code ?? t.message) === key);
    if (existing) {
      toasts.value = toasts.value.filter((t) => t.id !== existing.id);
    }
    const id = ++seq;
    toasts.value.push({ id, type: detail.type, message: detail.message, code: detail.code });
    setTimeout(() => {
      toasts.value = toasts.value.filter((t) => t.id !== id);
    }, TOAST_TTL_MS);
  }

  function clear(): void {
    toasts.value = [];
  }

  return { toasts, push, clear };
}

// —— App 级单例：api 拦截器与任意代码经 window "app:toast" 事件投递，ToastHost 消费 ——
const defaultQueue = createToastQueue();

export function pushToast(detail: ToastDetail): void {
  defaultQueue.push(detail);
}

export const globalToasts = defaultQueue.toasts;
