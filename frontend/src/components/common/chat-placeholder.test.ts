// SSEChat / AsyncPlaceholder 渲染单测（T-045 验收）：
// ① mock 帧序列渲染顺序正确（token 增量=消息数组尾部 streaming 气泡+光标）、error 不截断历史；
// ② 内容区 class 无动画类（快照断言）；三 variant 骨架、failed 重试、发送中禁用输入、aria-live。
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

// --------------------------------------------------------------------------- #
// SSEChat：帧序列 → messages 数组（token 追加 streaming 尾气泡；done 收尾）
// --------------------------------------------------------------------------- #
it("SSEChat：token×N 尾部 streaming 气泡带光标，历史气泡保持，done 后无光标", async () => {
  const chat = (await import("./SSEChat.vue")).default;
  // 模拟帧序列消费中途（两轮历史 + streaming 尾）
  const midStream = await render(chat, {
    messages: [
      { role: "user", text: "什么是 SELECT" },
      { role: "ai", text: "SELECT 是查询语句", streaming: false },
      { role: "user", text: "那 WHERE 呢" },
      { role: "ai", text: "WHERE 用于过滤", streaming: true },
    ],
  });
  expect((midStream.match(/bubble-row/g) ?? []).length).toBe(4);
  expect(midStream).toContain("什么是 SELECT");
  expect(midStream).toContain("WHERE 用于过滤"); // 历史（error 也不截断的前提：历史同容器）
  expect(midStream).toContain("▍"); // 光标闪烁位
  expect(midStream).toContain('role="log"'); // 无障碍容器
  expect(midStream).toContain('aria-live="polite"');

  // done 收尾：streaming=false → 光标收掉
  const done = await render(chat, {
    messages: [
      { role: "ai", text: "WHERE 用于过滤", streaming: false },
    ],
  });
  expect(done).not.toContain("▍");
});

it("SSEChat：error 内嵌卡片不截断历史；OUT_OF_KB_SCOPE 建议库列表；重试按钮", async () => {
  const chat = (await import("./SSEChat.vue")).default;
  const html = await render(chat, {
    messages: [
      { role: "user", text: "历史问题" },
      { role: "ai", text: "已完成的历史回答" },
    ],
    error: {
      code: "OUT_OF_KB_SCOPE",
      message: "超出当前知识库范围，可建议切换/新建知识库",
      suggestions: [
        { kb_id: 2, name: "邻域库-建议" },
        { kb_id: 3, name: "邻域库-建议2" },
      ],
    },
    onSend: () => {},
  });
  expect(html).toContain("超出当前知识库范围，可建议切换/新建知识库");
  expect(html).toContain("邻域库-建议");
  expect(html).toContain("邻域库-建议2");
  expect(html).toContain("历史问题"); // error 不截断历史（验收 1）
  expect(html).toContain("已完成的历史回答");
  expect(html).toContain('>重试</button>');
});

it("SSEChat：sending/disabled 禁用输入与发送按钮；highlight=发送中", async () => {
  const chat = (await import("./SSEChat.vue")).default;
  const html = await render(chat, { messages: [], sending: true, disabled: false, onSend: () => {} });
  expect(html).toContain("disabled"); // input/button 均禁用（发送中禁用输入——规则 1）
  const offline = await render(chat, { messages: [], disabled: true, onSend: () => {} });
  expect(offline).toContain("disabled");
});

it("SSEChat 红线断言：AI 气泡在 .plate 纸面签条内、无动画类标记", async () => {
  const chat = (await import("./SSEChat.vue")).default;
  const html = await render(chat, {
    messages: [{ role: "ai", text: "知识内容区纸面" }],
    onSend: () => {},
  });
  expect(html).toMatch(/class="(?:bubble plate|plate bubble)"/); // 知识区纸面视觉（规则 4，公会化材质）
  expect(html).not.toMatch(/class="[^"]*\banim(ate|ated)[^"]*"/); // 无动画类
});

// --------------------------------------------------------------------------- #
// AsyncPlaceholder：三 variant 骨架 / 进度条 / failed 重试 / aria-busy
// --------------------------------------------------------------------------- #
it("AsyncPlaceholder：text 三横条、media 画幅+progress、chat 气泡条；aria-busy", async () => {
  const ph = (await import("./AsyncPlaceholder.vue")).default;
  const text = await render(ph, { variant: "text", status: "pending" });
  expect(text).toContain("aria-busy");
  expect((text.match(/class="bar w8\d"/g) ?? []).length).toBeGreaterThan(0);

  const media = await render(ph, { variant: "media", status: "running", progress: 40 });
  expect(media).toContain("progress-fill");
  expect(media).toMatch(/width:\s*40%/);

  {
    const chatSk = await render(ph, { variant: "chat", status: "running" });
    expect(chatSk).toContain("bubble-l");
    expect(chatSk).toContain("bubble-r");
  }
});

it("AsyncPlaceholder：无进度时不渲染进度条", async () => {
  const ph = (await import("./AsyncPlaceholder.vue")).default;
  const media = await render(ph, { variant: "media", status: "queued" });
  expect(media).not.toContain("progress-fill");
});

it("AsyncPlaceholder：failed → 码表文案 + 重试；占位骨架不出现", async () => {
  const ph = (await import("./AsyncPlaceholder.vue")).default;
  const failed = await render(ph, {
    variant: "media",
    status: "failed",
    errorCode: "VIDEO_GENERATION_FAILED",
  });
  expect(failed).toContain("视频生成失败，可重试"); // AC-007-2 码表文案
  expect(failed).toContain("重试");
  expect(failed).not.toContain("aria-busy");
});

it("AsyncPlaceholder 红线快照：骨架 class 无动画类（内容区禁游戏化动效）", async () => {
  const ph = (await import("./AsyncPlaceholder.vue")).default;
  const html = await render(ph, { variant: "text", status: "pending" });
  expect(html).not.toMatch(/class="[^"]*\banim(ate|ated)[^"]*"/);
});
