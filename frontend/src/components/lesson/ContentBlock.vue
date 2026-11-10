<script setup lang="ts">
// ContentBlock（T-046 规则 1；frontend-design §3.5）：四模式课件渲染——
// title 大字 / overview / points×（heading+body+formula(code 块)+example）/ summary。
// 走时台化：课件=刻度与铭牌的静板——墨字 1.7 行距、formula 落 plate 底 code 位、
// example=黄铜左缘注签；知识区白底、零装饰（红线：内容区禁装饰呈现）；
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
      <h3 class="mode-title block-title">{{ props.content.title }}</h3>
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
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.mode-title {
  margin: 0;
}

.overview,
.point-body,
.plain,
.summary {
  margin: 0;
  line-height: 1.7;
  white-space: pre-wrap;
  color: var(--c-ink);
  font-size: var(--text-sm);
}

.point-heading,
.summary-heading {
  margin: var(--space-2) 0 0;
  font-size: var(--text-sm);
  color: var(--c-ink);
}

.formula {
  margin: var(--space-1) 0 0;
  padding: var(--space-3);
  background: var(--c-plate);
  border: 1px solid var(--c-hairline);
  overflow-x: auto;
}

.formula code {
  font-family: var(--font-num);
  font-size: var(--text-sm);
  color: var(--c-ink);
}

.example {
  margin: var(--space-1) 0 0;
  padding: var(--space-2) var(--space-3);
  background: var(--c-plate);
  border-left: 3px solid var(--c-primary);
  color: var(--c-ink-2);
  font-size: var(--text-xs);
}

.plain {
  font-size: var(--text-sm);
}
</style>
