<script setup lang="ts">
// ForgedCard 受锻索引卡（COMP-02，05-设计文档 §8）：点位卡正面=今日学什么（料面），
// 长按 300ms 翻出痕面（历次检验刻线），<300ms=短按进学习（锚点原生 click）。
// 键盘等价：Enter=进学习（锚点默认）、Space 长压=揭痕、Space 短按=进学习、Esc 收痕面。
// DOM 按 C3：a.forged-card > span.card-face-front + div.card-flame（痕面）；
// 旧 title 属性痕阅读体废止（C9 BAN——状态与估时已是可见文本）。
// 锤痕刻线口径（零假数据）：服务端仅提供点位 status——已掌握=锤痕 ≥1 条（真实判定结果）；
// 待检=学完待锤；其余=还没开过锤。逐条 check 明细无端点，不编造刻线。
import { computed } from "vue";
import { RouterLink } from "vue-router";
import { useForgePress } from "./useForgePress";

const props = withDefaults(
  defineProps<{
    to: string;
    title: string;
    estMinutes: number;
    status: string;
    /** 卡面估时单位文案：首页卡「5 分钟」/清单 chip「5min」 */
    unit?: string;
    testid?: string;
    compact?: boolean;
  }>(),
  { unit: "分钟", testid: "", compact: false },
);

const emit = defineEmits<{ (e: "open", to: string): void }>();

const pressApi = useForgePress({
  onOpen: () => emit("open", props.to), // 键盘 Space 短按=进学习（锚点默认 click 不含 Space）
});
const press = pressApi.press;

// 估时文案：compact 档「5min」（清单 chip 口径）／标准档「5 分钟」（首页卡口径）
const estText = computed(() =>
  props.unit === "min" ? `${props.estMinutes}min` : `${props.estMinutes} ${props.unit}`,
);

const marks = computed(() => {
  if (props.status === "已掌握") {
    return ["检验通过 · 已锻熟（锤痕 ≥1 条）"];
  }
  if (props.status === "待检") {
    return ["学完待检——锤一次就会留下第一条痕"];
  }
  return ["还没开过锤——检验一次后，锤痕会刻在这里"];
});
</script>

<template>
  <RouterLink
    :to="to"
    class="forged-card"
    :class="{ compact, pressed: press.down, open: press.open }"
    :data-testid="testid || undefined"
    :aria-label="`学习 ${title}`"
    draggable="false"
    @pointerdown="pressApi.handlers.pointerdown"
    @pointerup="pressApi.handlers.pointerup"
    @pointerleave="pressApi.handlers.pointerleave"
    @pointercancel="pressApi.handlers.pointercancel"
    @keydown="pressApi.handlers.keydown"
    @keyup="pressApi.handlers.keyup"
    @click.capture="pressApi.clickGuard"
  >
    <span class="card-face-front">
      <span class="card-title">{{ title }}</span>
      <span class="card-meta">
        <span class="card-est">{{ estText }}</span>
        <span class="card-status" :class="{ done: status === '已掌握' }">{{ status }}</span>
      </span>
    </span>
    <!-- 痕面：历次检验刻线（长按揭开；Esc 收） -->
    <div v-if="press.open" class="card-flame" role="status">
      <p class="flame-head">锤痕</p>
      <ul class="flame-marks">
        <li v-for="(m, i) in marks" :key="i" :style="{ animationDelay: `${i * 60}ms` }">{{ m }}</li>
      </ul>
    </div>
  </RouterLink>
</template>

<style scoped>
.forged-card {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-worn);
  background: var(--surface-paper);
  color: var(--text-primary);
  text-decoration: none;
  cursor: pointer;
  user-select: none;
  touch-action: manipulation; /* 触屏防歧义滚动（C7 ②） */
  transition: transform var(--motion-fast) var(--ease-standard),
    background-color var(--motion-fast) var(--ease-standard),
    box-shadow var(--motion-fast) var(--ease-standard);
}
.forged-card.pressed {
  /* 下压 3% + ember-deep 底（C4 pressed） */
  transform: scale(0.97);
  background: color-mix(in oklch, var(--ember-deep) 8%, var(--surface-paper));
  box-shadow: var(--pressed-inset);
  text-decoration: none;
}
.forged-card.open {
  box-shadow: var(--shadow-elev-2), var(--hairline);
  text-decoration: none;
}
.card-face-front {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.card-title {
  font-weight: 600;
  font-size: 14px;
  line-height: 1.65;
}
.card-meta {
  display: inline-flex;
  gap: 8px;
  align-items: center;
  flex: none;
}
.card-est {
  color: var(--text-secondary);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.card-status {
  font-size: 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-worn);
  padding: 2px 8px;
  color: var(--text-secondary);
  white-space: nowrap;
}
.card-status.done {
  border-color: var(--accent-strong);
  color: var(--accent-strong);
}
/* 痕面（刻线押印：每条 60ms stagger，8 条起递减——CSS 时长走 §11 stagger 规则） */
.card-flame {
  border-top: 1px dashed var(--color-border);
  padding-top: 6px;
}
.flame-head {
  margin: 0 0 4px;
  font-size: 12px;
  font-weight: 600;
  color: var(--accent-strong);
}
.flame-marks {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px; /* 刻线押印间距 4px（C5） */
}
.flame-marks li {
  font-size: 12px;
  color: var(--text-secondary);
  font-variant-numeric: tabular-nums;
  animation: mark-in var(--motion-base) var(--ease-snappy) both;
}
@keyframes mark-in {
  from {
    opacity: 0;
    transform: translateY(3px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
.forged-card.compact {
  padding: 4px 8px;
  border-radius: var(--radius-worn);
  gap: 2px;
}
.forged-card.compact .card-title {
  font-weight: 500;
  font-size: 13px;
}
.forged-card.compact .card-flame {
  min-width: 200px;
}
</style>
