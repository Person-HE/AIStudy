<script setup lang="ts">
// QuestionCard（T-027 规则 2）：测试题卡——题干+单选选项，作答值由父级 answers 管理。
// 走时台化：题卡=检验记录牌（题干大字 + 选项刻线行），radio 指示同为黄铜刻画。
import type { TestItem } from "../../services/diagnosis";

const props = defineProps<{ item: TestItem; answer?: string }>();
const emit = defineEmits<{ (e: "select", qid: string, choice: string): void }>();

function choose(choice: string) {
  emit("select", props.item.qid, choice);
}
</script>

<template>
  <!-- 公会化：摸底题卡=纸面卡（题干黑体 + mono 题号 + 刻线选项行） -->
  <div class="question-card panel">
    <p class="stem">
      <span class="stem-no num" aria-hidden="true">{{ item.qid }}</span>
      {{ item.stem }}
    </p>
    <label v-for="(opt, i) in item.options" :key="opt" class="option">
      <input
        type="radio"
        :name="item.qid"
        :value="opt"
        :checked="answer === opt"
        @change="choose(opt)"
      />
      <span class="opt-no num" aria-hidden="true">{{ i + 1 }}</span>
      <span class="opt-text">{{ opt }}</span>
    </label>
  </div>
</template>

<style scoped>
.question-card {
  display: flex;
  flex-direction: column;
  gap: var(--s2);
}

/* 题干：黑体记录牌大字 + mono 题号 */
.stem {
  margin: 0;
  font: 700 var(--fs-body) / 1.5 var(--display);
}

.stem-no {
  font-weight: 600;
  font-size: var(--fs-label);
  letter-spacing: 0.08em;
  color: var(--accent-deep);
  margin-right: var(--s2);
}

/* 选项：目录刻线行（radio + mono 编号 + 宋体选项） */
.option {
  display: grid;
  grid-template-columns: auto auto 1fr;
  align-items: center;
  gap: var(--s2);
  cursor: pointer;
  padding: var(--s2) 0;
  border-top: 1px solid var(--hairline);
  font-size: var(--fs-small);
}

.option input {
  accent-color: var(--guild);
}

.opt-no {
  font-size: var(--fs-label);
  letter-spacing: 0.08em;
  color: var(--accent-deep);
}

.opt-text {
  line-height: 1.5;
}
</style>
