<script setup lang="ts">
// QuestionCard（T-027 规则 2）：测试题卡——题干+单选选项，作答值由父级 answers 管理。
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
  gap: 8px;
}
.stem {
  font-weight: 600;
  margin: 0;
}
.option {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}
.option input {
  accent-color: var(--color-primary);
}
</style>
