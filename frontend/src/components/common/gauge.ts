/* gauge.ts —— 走时台共享走针单引擎（05-设计文档 §12.2）
   单 rAF 阻尼积分（弹簧 1：stiffness 170 / damping 26 / mass 1），
   把真实进度 + 落锤提交折算进根元素 --gauge-t；零假数据：进度来源必须是
   真实端点读数（achievement.progress、课件 sweep 等），缺位不动针。 */

let target = 0;
let value = 0;
let raf = 0;
let installed = false;

function reduced(): boolean {
  return typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

function step(): void {
  const k = 170;
  const c = 26;
  const m = 1;
  const dt = 0.016;
  const a = (-k * (value - target) - c * value) / m;
  value += a * dt * dt;
  value = value - (value - target) * 0.25;
  value += (target - value) * 0.18;
  if (Math.abs(target - value) < 0.001) value = target;
  if (typeof document !== "undefined") {
    document.documentElement.style.setProperty("--gauge-t", Math.max(0, Math.min(1, value)).toFixed(4));
  }
}

function tick(): void {
  step();
  raf = window.requestAnimationFrame(tick);
}

/** 挂上单例 ticker（App 挂载一次；卸载时停针） */
export function installGaugeTicker(): () => void {
  if (installed) return () => undefined;
  installed = true;
  if (typeof window !== "undefined" && typeof window.requestAnimationFrame === "function") {
    raf = window.requestAnimationFrame(tick);
  }
  return () => {
    installed = false;
    if (raf) {
      window.cancelAnimationFrame(raf);
      raf = 0;
    }
  };
}

/** 以真实进度定针（0..1）；reduced-motion 直接落点不积分 */
export function setGaugeTarget(t: number): void {
  if (!Number.isFinite(t)) return;
  const next = Math.max(0, Math.min(1, t));
  if (reduced()) {
    target = next;
    value = target;
    if (typeof document !== "undefined") {
      document.documentElement.style.setProperty("--gauge-t", value.toFixed(4));
    }
    return;
  }
  target = next;
}

/** 落锤提交：针 avance +delta（0.05 步进，封顶 1）——真实动作才有步进 */
export function nudgeGauge(delta = 0.05): void {
  setGaugeTarget(target + delta);
}

export function gaugeValue(): number {
  return value;
}
