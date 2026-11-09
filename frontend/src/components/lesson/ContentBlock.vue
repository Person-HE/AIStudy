<script setup lang="ts">
// ContentBlock（T-046 规则 1；frontend-design §3.5）：四模式课件渲染——
// title 大字 / overview / points×（heading+body+formula(code 块)+example）/ summary。
// 知识区视觉：白底 .k-card、无装饰动效（红线：内容区禁游戏化动效）；
// 非四模式 JSON（纯文本历史数据）回退 plain 段落。
import type { LessonContent } from "../../services/learn";

const props = defineProps<{
  content: LessonContent | null;
  plain: string; // 四模式解析失败时的整段纯文本回退
  status: "pending" | "ready" | "failed";
}>();

const hasModes = props.content !== null && props.content.points.length > 0;
</script>

<template>
  <div v-if="props.status === 'ready'" class="content k-card">
    <template v-if="hasModes && props.content">
      <h3 class="mode-title">{{ props.content.title }}</h3>
      <p class="overview">{{ props.content.overview }}</p>
      <section v-for="(p, i) in props.content.points" :key="i" class="point">
        <h4 class="point-heading">{{ `${i + 1}. ${p.heading}` }}</h4>
        <p class="point-body">{{ p.body }}</p>
        <pre v-if="p.formula" class="formula"><code>{{ p.formula }}</code></pre>
        <blockquote v-if="p.example" class="example">{{ `例：${p.example}` }}</blockquote>
      </section>
      <h4 class="summary-heading">小结</h4>
      <p class="summary">{{ props.content.summary }}</p>
    </template>
    <p v-else class="plain">{{ props.plain }}</p>
  </div>
</template>

<style scoped>
.content {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.mode-title {
  margin: 0;
  font-size: 20px;
}
.overview,
.point-body,
.plain,
.summary {
  margin: 0;
  line-height: 1.7;
  white-space: pre-wrap;
}
.point-heading,
.summary-heading {
  margin: 8px 0 0;
  font-size: 15px;
}
.formula {
  margin: 4px 0 0;
  padding: 10px;
  background: var(--surface);
  border-radius: var(--radius-worn);
  overflow-x: auto;
}
.formula code {
  font-feat: monospace;
  font-family: Consolas, Menlo, monospace;
  font-size: 13px;
}
.example {
  margin: 4px 0 0;
  padding: 8px 12px;
  background: var(--surface);
  border-left: 3px solid var(--accent-strong);
  color: var(--text-secondary);
  font-size: var(--text-xs);
}
.plain {
  font-size: 15px;
}
</style>
