// useForgePress（COMP-02 长按揭痕共用逻辑，05-设计文档 §8 落点：home/TodayList 点位卡
// 与 plans/ChecklistRow 点位 chip）：pointerdown 压 3% → 持续 300ms 揭开痕面 →
// ≥300ms 松手=收合延迟 200ms；<300ms=短按（锚点默认 click 已承担进学习，指针短按不重复路由）；
// 键盘 Space 长压=揭痕、Space 短按=onOpen()（锚点 Space 不触发 click，需显式路由）；
// Esc / pointercancel 立即收层。阈值 300ms/200ms 为 §7 token 邻接常量（--press-window 同源）。
import { onBeforeUnmount, reactive } from "vue";

const LONG_MS = 300; // 长按窗（--press-window）
const CLOSE_DELAY_MS = 200; // 揭开后松手 → 200ms 后收合（C2）

export interface ForgePress {
  press: { down: boolean; open: boolean };
  handlers: {
    pointerdown: (e: PointerEvent) => void;
    pointerup: (e: PointerEvent) => void;
    pointerleave: () => void;
    pointercancel: () => void;
    keydown: (e: KeyboardEvent) => void;
    keyup: (e: KeyboardEvent) => void;
  };
  clickGuard: (e: MouseEvent) => void;
  close: () => void;
}

export function useForgePress(opts: { onOpen: () => void }): ForgePress {
  const press = reactive({ down: false, open: false });
  let holdTimer = 0;
  let closeTimer = 0;
  let holdOpened = false; // 本次按压是否已揭开（用于拦截随后的原生 click）
  let viaKey = false;

  function clearHold(): void {
    if (holdTimer) {
      window.clearTimeout(holdTimer);
      holdTimer = 0;
    }
  }

  function down(): void {
    press.down = true;
    holdOpened = false;
    clearHold();
    holdTimer = window.setTimeout(() => {
      press.open = true;
      holdOpened = true;
      holdTimer = 0;
    }, LONG_MS);
  }

  function openNow(): void {
    press.open = true;
    holdOpened = true;
  }

  function close(): void {
    press.open = false;
    press.down = false;
    if (closeTimer) {
      window.clearTimeout(closeTimer);
      closeTimer = 0;
    }
  }

  function up(): void {
    const wasOpen = press.open;
    press.down = false;
    clearHold();
    if (wasOpen) {
      // ≥300ms：浮层 200ms 后收合（C2）
      if (closeTimer) window.clearTimeout(closeTimer);
      closeTimer = window.setTimeout(() => {
        press.open = false;
        closeTimer = 0;
      }, CLOSE_DELAY_MS);
      return;
    }
    if (viaKey) opts.onOpen(); // 键盘短按=进学习（锚点默认 click 不含 Space）
    // 指针短按：交给原生 click（等价单击进学习，UX-001 口径）
    viaKey = false;
  }

  const handlers = {
    pointerdown(e: PointerEvent): void {
      viaKey = false;
      (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId);
      down();
    },
    pointerup(): void {
      up();
    },
    pointerleave(): void {
      if (viaKey) return;
      // 无 capture 兜底：指针离开视为取消，收层回弹（不留按压悬挂态）
      clearHold();
      press.down = false;
    },
    pointercancel(): void {
      clearHold();
      close();
    },
    keydown(e: KeyboardEvent): void {
      if (e.code === "Space" && !e.repeat) {
        e.preventDefault(); // 防滚动
        viaKey = true;
        down();
      } else if (e.key === "Escape") {
        close(); // Esc 在浮层开启态立即收层（C10.3）
      }
    },
    keyup(e: KeyboardEvent): void {
      if (e.code === "Space") up();
    },
  };

  function clickGuard(e: MouseEvent): void {
    // 长按揭痕后的残余 click：拦截（preventDefault——vue-router 检查 defaultPrevented）
    if (!holdOpened) return;
    e.preventDefault();
    e.stopPropagation();
    holdOpened = false;
  }

  onBeforeUnmount(() => {
    clearHold();
    if (closeTimer) window.clearTimeout(closeTimer);
  });

  return { press, handlers, clickGuard, close };
}
