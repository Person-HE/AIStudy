<script setup lang="ts">
// ContentBlock（T-046 规则 1；frontend-design §3.5）：类型化课件渲染——
// title 大字 / overview / points×（heading+类型徽标+body+按类型 payload 结构化块）/ summary。
// 知识类型驱动改造（知识类型驱动的讲解内容设计方案）：一个学习点内多类型片段并存，
// 每条片段按 knowledge_type 渲染专属 payload 结构（定义/特征正反例/因果链/步骤四问/
// 部件表/符号表+推导/对比总表/情境策略）——讲义纸面风格不变，零装饰零动画（B19/红线）。
// 旧格式片段（无 knowledge_type/payload）回退 formula(code 块)+example 注签；
// 非四模式 JSON（纯文本历史数据）回退 plain 段落。
import { computed } from "vue";
import type { KnowledgeType, LessonContent, LessonPoint } from "../../services/learn";

const props = defineProps<{
  content: LessonContent | null;
  plain: string; // 四模式解析失败时的整段纯文本回退
  status: "pending" | "ready" | "failed";
}>();

const TYPE_LABELS: Record<KnowledgeType, string> = {
  fact: "事实",
  concept: "概念",
  principle: "原理",
  procedure: "流程",
  structure: "结构",
  formula: "公式",
  comparison: "对比",
  strategy: "策略",
};

interface PayloadBlock {
  kind: "text" | "list" | "steps" | "table" | "code" | "warn" | "quote";
  label: string;
  text?: string;
  items?: { label: string; sub?: string }[];
  head?: string[];
  rows?: string[][];
}

function str(v: unknown): string {
  return typeof v === "string" ? v : "";
}
function strList(v: unknown): string[] {
  return Array.isArray(v) ? (v.filter((x) => typeof x === "string") as string[]) : [];
}
function objList(v: unknown): Record<string, unknown>[] {
  return Array.isArray(v)
    ? (v.filter((x) => x !== null && typeof x === "object") as Record<string, unknown>[])
    : [];
}

function typeLabel(p: LessonPoint): string {
  return p.knowledge_type ? TYPE_LABELS[p.knowledge_type] : "";
}

/** payload → 通用渲染块（text/list/steps/table/code/warn/quote）；旧格式返回空走回退。 */
function blocksOf(p: LessonPoint): PayloadBlock[] {
  const pay = p.payload as Record<string, unknown> | null | undefined;
  if (!pay || !p.knowledge_type) return [];
  const b: PayloadBlock[] = [];
  switch (p.knowledge_type) {
    case "fact":
      if (str(pay.definition)) b.push({ kind: "text", label: "定义", text: str(pay.definition) });
      if (str(pay.origin)) b.push({ kind: "text", label: "这个名字怎么来的", text: str(pay.origin) });
      if (str(pay.example)) b.push({ kind: "quote", label: "锚定例", text: str(pay.example) });
      if (str(pay.confusion)) b.push({ kind: "warn", label: "易混警示", text: str(pay.confusion) });
      if (str(pay.memory_hook)) b.push({ kind: "text", label: "记忆钩", text: str(pay.memory_hook) });
      break;
    case "concept": {
      if (str(pay.definition)) b.push({ kind: "text", label: "定义", text: str(pay.definition) });
      const feats = strList(pay.features);
      if (feats.length) b.push({ kind: "list", label: "本质特征（缺一不可）", items: feats.map((s) => ({ label: s })) });
      const pos = strList(pay.positives).join("；");
      const neg = strList(pay.negatives).join("；");
      if (pos || neg) b.push({ kind: "table", label: "正例 / 反例划界", head: ["正例", "反例"], rows: [[pos || "—", neg || "—"]] });
      if (str(pay.why)) b.push({ kind: "text", label: "为什么需要它", text: str(pay.why) });
      break;
    }
    case "principle": {
      if (str(pay.phenomenon)) b.push({ kind: "text", label: "现象", text: str(pay.phenomenon) });
      const chain = strList(pay.causal_chain);
      if (chain.length) b.push({ kind: "steps", label: "因果链（逐环）", items: chain.map((s) => ({ label: s })) });
      if (str(pay.evidence)) b.push({ kind: "text", label: "证据", text: str(pay.evidence) });
      if (str(pay.misconception)) b.push({ kind: "warn", label: "反直觉澄清", text: str(pay.misconception) });
      if (str(pay.prediction)) b.push({ kind: "quote", label: "用原理预测", text: str(pay.prediction) });
      break;
    }
    case "procedure": {
      if (str(pay.overview)) b.push({ kind: "text", label: "总览", text: str(pay.overview) });
      const steps = objList(pay.steps).map((s) => ({
        label: str(s.action),
        sub: [str(s.how), str(s.why_here) ? `为什么在这一步：${str(s.why_here)}` : "", str(s.pitfall) ? `易错：${str(s.pitfall)}` : ""]
          .filter(Boolean)
          .join("；"),
      }));
      if (steps.length) b.push({ kind: "steps", label: "步骤（每步四问）", items: steps });
      const branches = strList(pay.branches);
      if (branches.length) b.push({ kind: "list", label: "判断分支", items: branches.map((s) => ({ label: s })) });
      if (str(pay.done_criteria)) b.push({ kind: "text", label: "完成判定", text: str(pay.done_criteria) });
      if (str(pay.example)) b.push({ kind: "quote", label: "完整示例", text: str(pay.example) });
      break;
    }
    case "structure": {
      if (str(pay.whole)) b.push({ kind: "text", label: "整体", text: str(pay.whole) });
      const parts = objList(pay.parts).map((s) => [str(s.name), str(s.where) || "—", str(s.function)]);
      if (parts.length) b.push({ kind: "table", label: "组成部件", head: ["部件", "位置/形态", "功能"], rows: parts });
      const rels = strList(pay.relations);
      if (rels.length) b.push({ kind: "list", label: "部件间关系", items: rels.map((s) => ({ label: s })) });
      if (str(pay.operation)) b.push({ kind: "text", label: "整体运作", text: str(pay.operation) });
      break;
    }
    case "formula": {
      if (str(pay.formula)) b.push({ kind: "code", label: "公式", text: str(pay.formula) });
      const syms = objList(pay.symbols).map((s) => [str(s.sym), str(s.meaning), str(s.unit) || "—"]);
      if (syms.length) b.push({ kind: "table", label: "符号含义", head: ["符号", "含义", "单位"], rows: syms });
      if (str(pay.intuition)) b.push({ kind: "text", label: "直觉翻译", text: str(pay.intuition) });
      const deriv = objList(pay.derivation).map((s) => ({ label: str(s.eq), sub: `依据：${str(s.why)}` }));
      if (deriv.length) b.push({ kind: "steps", label: "推导（每步注依据）", items: deriv });
      if (str(pay.example)) b.push({ kind: "quote", label: "例题", text: str(pay.example) });
      if (str(pay.conditions)) b.push({ kind: "warn", label: "适用条件与易错", text: str(pay.conditions) });
      break;
    }
    case "comparison": {
      const subjects = strList(pay.subjects);
      const rows = objList(pay.dimensions).map((d) => [str(d.dim), ...strList(d.values)]);
      if (subjects.length && rows.length) b.push({ kind: "table", label: "对比总表（维度横扫）", head: ["维度", ...subjects], rows });
      if (str(pay.common)) b.push({ kind: "text", label: "为什么容易被混", text: str(pay.common) });
      if (str(pay.memory_hook)) b.push({ kind: "text", label: "记忆钩", text: str(pay.memory_hook) });
      if (str(pay.quiz)) b.push({ kind: "quote", label: "辨析快测", text: str(pay.quiz) });
      break;
    }
    case "strategy": {
      const sit = strList(pay.situations);
      if (sit.length) b.push({ kind: "list", label: "什么时候用", items: sit.map((s) => ({ label: s })) });
      const steps = strList(pay.steps);
      if (steps.length) b.push({ kind: "steps", label: "策略本体", items: steps.map((s) => ({ label: s })) });
      if (str(pay.rationale)) b.push({ kind: "text", label: "为什么有效", text: str(pay.rationale) });
      if (str(pay.antipattern)) b.push({ kind: "warn", label: "反面教材", text: str(pay.antipattern) });
      if (str(pay.transfer)) b.push({ kind: "text", label: "迁移提示", text: str(pay.transfer) });
      break;
    }
  }
  return b;
}

const hasModes = computed(() => props.content !== null && props.content.points.length > 0);
</script>

<template>
  <div v-if="props.status === 'ready'" class="content k-card">
    <template v-if="hasModes && props.content">
      <h3 class="mode-title block-title">{{ props.content.title }}</h3>
      <p class="overview">{{ props.content.overview }}</p>
      <!-- 帧带：真实分节刻度（取自 points，不虚构；装饰性索引，aria-hidden 防重复朗读） -->
      <div class="film-ruler" aria-hidden="true">
        <span v-for="(p, i) in props.content.points" :key="i" class="film-ruler__tick">
          <span class="film-ruler__no num">{{ String(i + 1).padStart(2, "0") }}</span>
          <span class="film-ruler__head">{{ p.heading }}</span>
        </span>
      </div>
      <section v-for="(p, i) in props.content.points" :key="i" class="point">
        <h4 class="point-heading">
          {{ `${i + 1}. ${p.heading}` }}
          <span v-if="typeLabel(p)" class="type-chip num">{{ typeLabel(p) }}</span>
        </h4>
        <p class="point-body">{{ p.body }}</p>
        <!-- 类型化 payload 结构块（知识类型驱动） -->
        <template v-if="blocksOf(p).length">
          <div v-for="(blk, bi) in blocksOf(p)" :key="bi" class="payload-block" :class="`pb-${blk.kind}`">
            <span class="pb-label">{{ blk.label }}</span>
            <p v-if="blk.kind === 'text' || blk.kind === 'warn' || blk.kind === 'quote'" class="pb-text">{{ blk.text }}</p>
            <pre v-else-if="blk.kind === 'code'" class="formula"><code>{{ blk.text }}</code></pre>
            <ul v-else-if="blk.kind === 'list'" class="pb-list">
              <li v-for="(it, li) in blk.items" :key="li">{{ it.label }}</li>
            </ul>
            <ol v-else-if="blk.kind === 'steps'" class="pb-steps">
              <li v-for="(it, si) in blk.items" :key="si">
                <span class="pb-step-label">{{ it.label }}</span>
                <span v-if="it.sub" class="pb-step-sub">{{ it.sub }}</span>
              </li>
            </ol>
            <div v-else-if="blk.kind === 'table'" class="pb-table-wrap">
              <table class="pb-table">
                <thead>
                  <tr><th v-for="(h, hi) in blk.head" :key="hi">{{ h }}</th></tr>
                </thead>
                <tbody>
                  <tr v-for="(row, ri) in blk.rows" :key="ri">
                    <td v-for="(cell, ci) in row" :key="ci">{{ cell }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </template>
        <!-- 旧格式回退：formula(code 块)+example 注签 -->
        <template v-else>
          <pre v-if="p.formula" class="formula"><code>{{ p.formula }}</code></pre>
          <blockquote v-if="p.example" class="example">{{ `例：${p.example}` }}</blockquote>
        </template>
      </section>
      <h4 class="summary-heading">小结</h4>
      <p class="summary">{{ props.content.summary }}</p>
    </template>
    <p v-else class="plain">{{ props.plain }}</p>
  </div>
</template>

<style scoped>
/* 原文卷轴/讲义纸面：宋体正文 17px 可读；知识点编号 mono 金褐（scoped 只布局与尺度） */
.content {
  padding: var(--s5);
  display: grid;
  gap: var(--s4);
}

.mode-title {
  margin: 0;
}

.overview,
.point-body,
.summary,
.plain {
  font-size: var(--fs-body);
  line-height: 1.8;
  white-space: pre-wrap;
  color: var(--ink);
}

/* 帧带：横向 hairline 刻度（2px 墨线脊柱 + 刻度垂针） */
.film-ruler {
  display: flex;
  gap: var(--s4);
  overflow-x: auto;
  border-top: 2px solid var(--ink);
  padding-top: var(--s2);
  padding-bottom: var(--s1);
}

.film-ruler__tick {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: baseline;
  gap: var(--s1);
  border-left: 1px solid var(--line);
  padding-left: var(--s2);
}

.film-ruler__no {
  font-size: var(--fs-label);
  font-weight: 700;
  letter-spacing: .08em;
  color: var(--accent-deep);
}

.film-ruler__head {
  font-size: var(--fs-small);
  color: var(--muted);
}

.point {
  display: grid;
  gap: var(--s2);
  border-top: 1px solid var(--hairline);
  padding-top: var(--s3);
}

.point-heading {
  font: 700 var(--fs-body)/1.5 var(--display);
  display: flex;
  align-items: baseline;
  gap: var(--s2);
}

/* 知识点编号（文本节点内）→ 首字符 mono 金褐 */
.point-heading::first-letter {
  font-family: var(--mono);
  color: var(--accent-deep);
}

/* 类型徽标：mono 小铭牌（讲义纸面语言，非装饰件） */
.type-chip {
  font: 600 var(--fs-label)/1 var(--mono);
  color: var(--accent-deep);
  border: 1px solid var(--hairline);
  border-radius: 3px;
  padding: 3px 8px;
  letter-spacing: .1em;
  white-space: nowrap;
}

.formula {
  margin: 0;
  padding: var(--s3) var(--s4);
  background: var(--surface-2);
  border: 1px solid var(--hairline);
  border-left: 3px solid var(--accent-deep);
  overflow-x: auto;
}

.formula code {
  font-family: var(--mono);
  font-size: var(--fs-small);
  color: var(--ink);
}

.example {
  margin: 0;
  padding: var(--s2) var(--s3);
  border-left: 3px solid var(--guild);
  color: var(--muted);
  font-size: var(--fs-small);
  line-height: 1.7;
}

.summary-heading {
  border-top: 2px solid var(--ink);
  padding-top: var(--s3);
  font: 900 var(--fs-body)/1.4 var(--display);
}

.plain {
  font-size: var(--fs-body);
}

/* ---- 类型化 payload 结构块（讲义纸面：铭牌 + 结构化内容，零装饰） ---- */
.payload-block {
  display: grid;
  gap: var(--s1);
}

.pb-label {
  font: 700 var(--fs-label)/1.4 var(--mono);
  letter-spacing: .06em;
  color: var(--muted);
}

.pb-text {
  margin: 0;
  font-size: var(--fs-small);
  line-height: 1.75;
  color: var(--ink);
}

.pb-warn .pb-text {
  padding: var(--s2) var(--s3);
  border-left: 3px solid var(--guild);
  background: var(--surface-2);
}

.pb-quote .pb-text {
  padding: var(--s2) var(--s3);
  border-left: 3px solid var(--line);
  color: var(--muted);
}

.pb-list {
  margin: 0;
  padding-left: 1.4em;
  font-size: var(--fs-small);
  line-height: 1.8;
  color: var(--ink);
}

.pb-steps {
  margin: 0;
  padding-left: 1.6em;
  display: grid;
  gap: var(--s1);
}

.pb-steps li::marker {
  font-family: var(--mono);
  color: var(--accent-deep);
}

.pb-step-label {
  font-size: var(--fs-small);
  color: var(--ink);
  line-height: 1.7;
}

.pb-step-sub {
  display: block;
  font-size: var(--fs-label);
  color: var(--muted);
  line-height: 1.6;
}

.pb-table-wrap {
  overflow-x: auto;
}

.pb-table {
  border-collapse: collapse;
  width: 100%;
  font-size: var(--fs-label);
}

.pb-table th,
.pb-table td {
  border: 1px solid var(--hairline);
  padding: var(--s1) var(--s2);
  text-align: left;
  vertical-align: top;
  line-height: 1.6;
}

.pb-table th {
  background: var(--surface-2);
  font-weight: 700;
  color: var(--ink);
  white-space: nowrap;
}

.pb-table td {
  color: var(--ink);
}
</style>
