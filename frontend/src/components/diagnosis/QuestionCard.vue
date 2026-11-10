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
  <div class="question-card k-card">
    <p class="stem">{{ item.stem }}</p>
    <label v-for="opt in item.options" :key="opt" class="option">
      <input
        type="radio"
        :name="item.qid"
        :value="opt"
        :checked="answer === opt"
        @change="choose(opt)"
      />
      <span>{{ opt }}</span>
    </label>
  </div>
</template>

<style scoped>
.question-card {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.stem {
  margin: 0;
  font-size: var(--text-md);
  line-height: 1.5;
}

.option {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  cursor: pointer;
  padding: var(--space-1) 0;
  border-top: 1px solid var(--c-hairline);
  font-size: var(--text-sm);
}

.option input {
  accent-color: var(--c-primary);
}
</style>
