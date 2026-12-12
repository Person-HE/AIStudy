<script setup lang="ts">
// 养成条 GameBar（T-111 区块②；frontend-design §3.1/§4）：GET /achievement →
// level/exp/progress；exp 变化时数字跳动（600ms bump，SSR 静态呈现，实机核验交互动）。
// 走时台化：等级环——SVG 双刻环（外环刻度 + 内弧真实进度），Lv 读数居中；
// exp 起 600ms 单摆一次；进度只认真实 progress（C8 零假：无数据停 0）。
// 失败 → EmptyState 占位（rule 3 独立降级）。
import { computed, ref, watch } from "vue";
import EmptyState from "../common/EmptyState.vue";
import type { HomeState } from "../../services/home";

const props = defineProps<{ state: HomeState }>();

const bump = ref(false); // 「涨经验跳动」节拍（@keyframes bump-once）
const lastExp = ref<number | null>(null);

const pct = computed(() => {
  const p = props.state.achieve?.progress ?? 0;
  return Math.min(100, Math.max(0, Math.round(p * 100)));
});

// 等级环弧位（真实进度；零假：achieve 缺位 → 弧停 0）
const ARC_C = 2 * Math.PI * 44; // r=44 的周长
const arcDash = computed(() => `${((pct.value / 100) * ARC_C).toFixed(2)} ${ARC_C.toFixed(2)}`);

watch(
  () => props.state.achieve?.exp,
  (next) => {
    if (lastExp.value !== null && next !== null && next > lastExp.value) {
      bump.value = true;
      window.setTimeout(() => (bump.value = false), 600);
    }
    lastExp.value = next ?? null;
  },
);
</script>

<template>
  <!-- 呢绒 HUD 主读数：Lv 大读数 + XP 条 + 三维读数（level/exp/progress/attributes 全来自 /achievement，零假） -->
  <section class="hud-block" data-testid="gamebar-block">
    <h2 class="hud-name label">养成</h2>
    <EmptyState v-if="state.achieveErr" title="养成数据暂不可看" hint="稍后会自动重试" />
    <template v-else-if="state.achieve">
      <p class="hud-level">
        <span class="hud-lv num">Lv.{{ state.achieve.level }}</span>
        <span class="hud-exp num" :class="{ bump }" data-testid="gamebar-exp">{{ Math.round(state.achieve.exp) }} exp</span>
      </p>
      <div
        class="hud-xp"
        role="progressbar"
        aria-label="经验进度"
        :aria-valuenow="pct"
        aria-valuemin="0"
        aria-valuemax="100"
      >
        <span class="hud-xp-fill" :style="{ width: `${pct}%` }"></span>
        <span class="hud-xp-num num">{{ pct }}%</span>
      </div>
      <dl class="hud-attrs">
        <div class="attr"><dt>专注</dt><dd>{{ state.achieve.attributes.focus }}</dd></div>
        <div class="attr"><dt>记忆</dt><dd>{{ state.achieve.attributes.memory }}</dd></div>
        <div class="attr"><dt>逻辑</dt><dd>{{ state.achieve.attributes.logic }}</dd></div>
      </dl>
    </template>
    <EmptyState v-else title="正在载入养成数据…" />
  </section>
</template>

<style scoped>
/* 呢绒 HUD 内部（velvet 面料由 Home .hud 提供）：读数层级 Lv 大读数 / 属性数值 / 元信息 */
.hud-block {
  display: grid;
  gap: var(--s3);
  min-width: 0;
}

.hud-name {
  color: var(--accent);
}

.hud-level {
  display: flex;
  align-items: baseline;
  gap: var(--s3);
  flex-wrap: wrap;
}

.hud-lv {
  font: 900 clamp(40px, 4vw, 56px) / 1 var(--display);
  letter-spacing: -0.02em;
  color: var(--surface);
}

.hud-exp {
  font-weight: 500;
  font-size: var(--fs-small);
  letter-spacing: 0.08em;
  color: var(--surface);
  opacity: 0.85;
}

/* 涨经验跳动：280ms，只碰 transform（Home 动效 ≤300ms） */
.bump {
  animation: bump-once 280ms var(--ease-out);
}

@keyframes bump-once {
  0% { transform: scale(1); }
  40% { transform: scale(1.12); }
  100% { transform: scale(1); }
}

/* XP 条 = 材料生长：只过渡 width（260ms） */
.hud-xp {
  position: relative;
  height: 20px;
  border-radius: var(--r-chip);
  background: rgba(0, 0, 0, 0.35);
  box-shadow: inset 0 2px 4px rgba(0, 0, 0, 0.4);
}

.hud-xp-fill {
  position: absolute;
  inset: 2px auto 2px 2px;
  border-radius: var(--r-chip);
  background: linear-gradient(90deg, var(--accent-deep), var(--accent) 70%);
  transition: width var(--t-view) var(--ease-out);
}

.hud-xp-num {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  font-size: var(--fs-label);
  letter-spacing: 0.08em;
  color: var(--surface);
  text-shadow: 0 1px 0 rgba(0, 0, 0, 0.5);
}

/* 三维真实读数（无 bar——契约无上限刻度，不编比例，C8 零假） */
.hud-attrs {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: var(--s2) var(--s4);
}
</style>
