// 学习页渲染单测（T-046 验收 1/2 + T-047 离线态前端面）：
// ContentBlock 四模式全渲染（formula/example/code 块）、MediaCard/AsyncPlaceholder/B19 无动画类、
// LearnDoneBar chip 即时更新（待检）与离线禁用文案；节点注入 fake deps（不出网）。
import { beforeAll, expect, it } from "vitest";
import { createSSRApp, defineComponent, h } from "vue";
import { renderToString } from "vue/server-renderer";

beforeAll(() => {
  globalThis.window = { location: { origin: "http://127.0.0.1:8787" } } as never;
});

async function render(comp: object, props: Record<string, unknown> = {}): Promise<string> {
  const html = await renderToString(
    createSSRApp(defineComponent({ render: () => h(comp, props) })),
  );
  return html.replace(/<!--[^>]*-->/g, "");
}

const CONTENT = {
  title: "SELECT 语句精讲",
  overview: "这一小点把 SELECT…",
  points: [
    { heading: "基本形态", body: "正文一", formula: "SELECT a FROM t", example: "查教室名单" },
    { heading: "过滤", body: "正文二", formula: null, example: null },
  ],
  summary: "小结文字",
};

it("ContentBlock：四模式字段全渲染（title/overview/points×heading/body/formula(code)/example/summary）", async () => {
  const block = (await import("../components/lesson/ContentBlock.vue")).default;
  const html = await render(block, { content: CONTENT, plain: "", status: "ready" });
  expect(html).toContain("SELECT 语句精讲");
  expect(html).toContain("这一小点把 SELECT…");
  expect(html).toContain("1. 基本形态");
  expect(html).toContain("2. 过滤");
  expect(html).toContain("正文一");
  expect(html).toMatch(/<code[^>]*>SELECT a FROM t<\/code>/); // formula → code 块
  expect(html).toContain("例：查教室名单");
  expect(html).toContain("小结");
  expect(html).toContain("小结文字");
  expect(html).toContain('class="content k-card"'); // 知识区白底
});

it("ContentBlock：非四模式 JSON 回退 plain 文本段落", async () => {
  const block = (await import("../components/lesson/ContentBlock.vue")).default;
  const html = await render(block, { content: null, plain: "历史纯文本课件", status: "ready" });
  expect(html).toContain("历史纯文本课件");
  expect(html).not.toContain("k-card content");
});

// 知识类型驱动改造：一个学习点多类型片段并存——formula/strategy 各自 payload 结构化渲染
const TYPED_CONTENT = {
  title: "导数与加速度",
  overview: "同一小点内公式与策略并存",
  points: [
    {
      heading: "加速度公式",
      knowledge_type: "formula",
      body: "式子怎么来的。",
      payload: {
        formula: "a = Δv/Δt",
        symbols: [{ sym: "a", meaning: "加速度", unit: "m/s²" }],
        derivation: [{ eq: "a = Δv/Δt", why: "定义式" }],
        intuition: "速度变化的快慢",
        conditions: "匀变速才恒定",
      },
    },
    {
      heading: "审题三步法",
      knowledge_type: "strategy",
      body: "遇到应用题先这么干。",
      payload: {
        situations: ["应用题读不完"],
        steps: ["圈条件", "列关系", "再下笔"],
        antipattern: "读完就写必然漏条件",
      },
    },
  ],
  summary: "小结",
} as never;

it("ContentBlock：类型化 payload 渲染（类型徽标/符号表/推导依据/策略情境）", async () => {
  const block = (await import("../components/lesson/ContentBlock.vue")).default;
  const html = await render(block, { content: TYPED_CONTENT, plain: "", status: "ready" });
  expect(html).toMatch(/type-chip[^>]*>公式</); // 类型徽标（mono 铭牌）
  expect(html).toMatch(/type-chip[^>]*>策略</);
  expect(html).toContain("符号含义"); // formula 符号表
  expect(html).toContain("加速度");
  expect(html).toContain("m/s²");
  expect(html).toContain("依据：定义式"); // 推导每步注依据
  expect(html).toContain("直觉翻译");
  expect(html).toContain("适用条件与易错");
  expect(html).toContain("什么时候用"); // strategy 情境清单
  expect(html).toContain("应用题读不完");
  expect(html).toContain("反面教材");
  expect(html).toContain("读完就写必然漏条件");
  // 红线（learn-content-no-anim）：类型化块零动画类
  expect(html).not.toMatch(/animation\s*:/);
  expect(html).not.toMatch(/class="[^"]*\banim(ate|ated)[^"]*"/);
});

it("MediaCard：ready 渲染原生 video（file_url）+ 不满意反馈位；failed 码表文案+重试", async () => {
  const card = (await import("../components/lesson/MediaCard.vue")).default;
  const ready = await render(card, {
    mediaType: "video",
    block: { status: "ready", media_id: 3, file_url: "/api/v1/files/u1/a.webm" },
  });
  expect(ready).toContain("<video");
  expect(ready).toContain('src="/api/v1/files/u1/a.webm"');
  expect(ready).toContain("不满意?");
  const failed = await render(card, {
    mediaType: "animation",
    block: { status: "failed", media_id: 4, error_code: "ANIMATION_GENERATION_FAILED" },
  });
  expect(failed).toContain("动画生成失败，可重试");
  expect(failed).toContain(">重试</button>");
});

it("LearnDoneBar：chip 即时更新；学习中可点；离线禁用带文案", async () => {
  const bar = (await import("../components/lesson/LearnDoneBar.vue")).default;
  const done = await render(bar, {
    lpStatus: "学习中",
    completing: false,
    studySeconds: 75,
    estMinutes: 5,
    offline: false,
  });
  expect(done).toContain("已学习 1 分钟（含视频采样）");
  // COMP-03 结构性变化（UX-005 落锤件）：学完了=StrikeButton——label 在 strike-label span、按钮收尾
  expect(done).toMatch(/class="strike[^"]*"/);
  expect(done).toMatch(/<span class="strike-label"[^>]*>学完了<\/span><\/button>/);
  expect(done).not.toMatch(/<button[^>]*>学完了/); // 不再是裸按钮直排文本
  expect(done).not.toMatch(/disabled/);
  // 学完回执后（chip 待检）：按钮禁用防重（complete 非幂等——B3）
  const afterDone = await render(bar, {
    lpStatus: "待检",
    completing: false,
    studySeconds: 75,
    estMinutes: 5,
    offline: false,
  });
  expect(afterDone).toContain("待检"); // chip 即时更新（验收 2 服务层置位回传）
  expect(afterDone).toMatch(/disabled/);
  const offline = await render(bar, {
    lpStatus: "学习中",
    completing: false,
    studySeconds: 0,
    estMinutes: 5,
    offline: true,
  });
  expect(offline).toContain("离线中：标记学完需联网");
  expect(offline).toMatch(/disabled/);
  expect(offline).toContain("已学习 5 分钟"); // 无采样 → est_minutes 兜底展示
});

it("Learn 红线：课件区无动画类（B19 正文不落地 localStorage 的代码面在 learn.ts 断言）", async () => {
  const block = (await import("../components/lesson/ContentBlock.vue")).default;
  const html = await render(block, { content: CONTENT, plain: "", status: "ready" });
  expect(html).not.toMatch(/class="[^"]*\banim(ate|ated)[^"]*"/);
});
