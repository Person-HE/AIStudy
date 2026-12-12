<script setup lang="ts">
// 复习页 /review（T-075 v2 · 检验式复习 2026-12-04；frontend-design §3.8）：
// 顶部今日待复习大计数 + upcoming 迷你 7 天条；due 语义 tab（今日/逾期/全部，默认 today
// ——后端 Literal 同键）；列表 ReviewCard（title+due chip 逾期红标）→ 重新学 /learn/{lpId}
// + 「去检验」/check/{lpId}——复习=对该点的检验（判定由后端钩子自动结转任务，无提交端点）；
// 空态「暂无到期复习，去学点新内容」CTA /plan（B4 路径 /plan 非 /plans）；
// 离线列表可看（session.offline）；忙碌占位 loading。
import { computed, onActivated, onMounted } from "vue";
import { RouterLink } from "vue-router";
import EmptyState from "../components/common/EmptyState.vue";
import ReviewCard from "../components/review/ReviewCard.vue";
import UpcomingBar from "../components/review/UpcomingBar.vue";
import { DUE_TABS, createReviewBoard, dueLabel, type DueFilter } from "../services/review";

const board = createReviewBoard();
const state = board.state;

const empty = computed(() => !state.loading && state.items.length === 0 && state.errorCode === "");

function failText(): string {
  return state.errorCode ? "复习列表拉取失败，稍后重试" : "";
}

async function refresh(): Promise<void> {
  await board.load(state.due);
  void board.loadUpcoming();
  void board.loadTodayCount();
}

onMounted(() => {
  // 默认今日；今日为空但有逾期积压时自动落"逾期"tab——否则用户见"0 项 + 空态"
  // 会误判无复习任务（侧栏/首页旗标已按 today+overdue 计数，落点需与之呼应）。
  void (async () => {
    await board.load(state.due);
    if (state.errorCode === "" && state.items.length === 0 && state.due === "today") {
      const overdue = await board
        .load("overdue")
        .then(() => state.items.length > 0)
        .catch(() => false);
      if (!overdue && state.due === "overdue") await board.load("today"); // 皆空回今日空态
    }
  })();
  void board.loadUpcoming();
  void board.loadTodayCount();
});

// 检验完成返回回访台：定向重载（任务已被后端钩子结转，列表即时反映）
onActivated(() => {
  void refresh();
});
</script>

<template>
  <div class="review-page">
    <!-- 视图题：复习 · 回访台（罗盘站名同源）；空→中：大留白 + 时刻表刻度 + 委托单链 -->
    <header class="review-head">
      <div class="head-main">
        <p class="head-kicker label">复习 · 回访台</p>
        <h1 class="page-title">复习</h1>
        <p class="page-sub block-hint">艾宾浩斯基线 × 执事按掌握度微调</p>
      </div>
      <p class="today-count" data-testid="today-count">
        今日待复习 <b>{{ state.todayCount }}</b> 项
      </p>
    </header>

    <!-- 时刻表：艾宾浩斯刻度带（hairline 轴；只排真实数据节点，不放假节点） -->
    <figure v-if="state.items.length > 0 || state.upcoming.length > 0" class="dial">
      <div class="dial__axis">
        <!-- 到期委托的基线档位节点：实心点=到期，金旗=即将到期（形状+颜色双编码） -->
        <template v-if="state.items.length > 0">
          <span
            v-for="t in [
              ['5m', '5分'],
              ['30m', '30分'],
              ['12h', '12时'],
              ['1d', '1天'],
              ['2d', '2天'],
              ['4d', '4天'],
              ['7d', '7天'],
              ['15d', '15天'],
              ['30d', '30天'],
            ].filter((kv) => state.items.some((it) => it.baseline_interval === kv[0]))"
            :key="t[0]"
            class="tick"
            :class="
              state.items.some(
                (it) => it.baseline_interval === t[0] && new Date(it.due_at).getTime() < Date.now(),
              )
                ? 'is-due'
                : 'is-next'
            "
          >
            <span class="tick__lab num">{{ t[1] }}</span>
          </span>
        </template>
        <!-- 列表为空时按 upcoming 真实排期排刻度（MM/DD 读数，金旗=即将到期） -->
        <template v-else>
          <span
            v-for="d in state.upcoming
              .map((u) => dueLabel(u.due_at).slice(0, 5))
              .filter((v, idx, arr) => arr.indexOf(v) === idx)"
            :key="d"
            class="tick is-next"
          >
            <span class="tick__lab num">{{ d }}</span>
          </span>
        </template>
      </div>
      <figcaption v-if="state.items.length > 0" class="dial__cap">
        基线档位刻度 · 实心点=到期 · 金旗=即将到期
      </figcaption>
      <figcaption v-else class="dial__cap">排期刻度 · 金旗=即将到期</figcaption>
    </figure>

    <div class="review-grid">
      <div class="review-main">
        <div class="due-tabs tabs" role="tablist" aria-label="复习范围">
          <button
            v-for="tab in DUE_TABS"
            :key="tab.key"
            type="button"
            role="tab"
            :aria-selected="state.due === tab.key"
            :class="state.due === tab.key ? 'active' : ''"
            @click="board.load(tab.key as DueFilter)"
          >
            {{ tab.label }}
          </button>
        </div>

        <p v-if="failText()" class="fail muted" data-testid="list-error">{{ failText() }}</p>

        <!-- 到期委托链：slip is-review（虚线 warn 边 + 图钉 + 宋体标题 + mono 到期时间） -->
        <div v-if="state.items.length > 0" class="review-list" role="list" aria-label="到期回访委托">
          <ReviewCard v-for="item in state.items" :key="item.review_task_id" :item="item" />
        </div>

        <p v-if="state.loading" class="muted loading" data-testid="loading">加载中…</p>

        <EmptyState v-if="empty" title="暂无到期复习" hint="去学点新内容">
          <RouterLink class="cta btn btn-primary" to="/plan">去计划</RouterLink>
        </EmptyState>
      </div>

      <!-- 即将到来签条行（mono 读数 + chip 签条） -->
      <aside class="review-side">
        <UpcomingBar :items="state.upcoming" />
      </aside>
    </div>
  </div>
</template>

<style scoped>
/* 复习 · 回访台：空→中——视图题大留白 + 时刻表刻度带 + 委托单链（非对称 1fr/320px，≤900 单列） */
.review-page {
  display: grid;
  gap: var(--s6);
}

/* ---------- 视图题 ---------- */
.review-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--s4) var(--s6);
  padding-bottom: var(--s5);
  border-bottom: 1px solid var(--hairline);
}

.head-main {
  display: grid;
  gap: var(--s2);
  min-width: 0;
}

.head-kicker {
  color: var(--accent-deep);
}

.page-title {
  font: 900 var(--fs-display) / 1 var(--display);
  letter-spacing: -0.02em;
}

.page-sub {
  margin-top: var(--s1);
  max-width: 68ch;
}

/* 今日大计数：mono 主读数（回访台读数层） */
.today-count {
  font: 500 var(--fs-small) / 1.4 var(--mono);
  letter-spacing: 0.06em;
  color: var(--muted);
  white-space: nowrap;
}

.today-count b {
  display: inline-block;
  min-width: 1.4em;
  margin: 0 var(--s2);
  font: 700 clamp(40px, 4.4vw, 64px) / 0.9 var(--mono);
  font-variant-numeric: tabular-nums;
  color: var(--accent-deep);
  text-align: center;
}

/* ---------- 时刻表刻度带 ---------- */
.dial {
  margin: 0;
  display: grid;
  gap: var(--s3);
}

.dial__axis {
  display: flex;
  align-items: flex-start;
  justify-content: flex-start;
  gap: var(--s6);
  position: relative;
  padding-top: var(--s4);
  min-height: 64px;
  overflow-x: auto;
}

/* hairline 主轴：只标真实节点，轴线延向未来 */
.dial__axis::before {
  content: "";
  position: absolute;
  top: calc(var(--s4) + 6px);
  left: 0;
  right: 0;
  height: 1px;
  background: var(--hairline);
}

.tick {
  position: relative;
  flex: none;
  display: grid;
  justify-items: center;
  gap: var(--s2);
}

/* 刻度点：空心=节点在册；实心 seal=到期；金环+旗=即将到期（形状+颜色双编码） */
.tick::before {
  content: "";
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 2px solid var(--ink);
  background: var(--bg);
}

.tick__lab {
  font-size: var(--fs-label);
  color: var(--muted);
}

.tick.is-due::before {
  background: var(--seal);
  border-color: var(--seal);
}

.tick.is-due .tick__lab {
  color: var(--seal);
  font-weight: 700;
}

.tick.is-next::before {
  border-color: var(--accent-deep);
}

/* 金旗：下一站旗标 */
.tick.is-next::after {
  content: "";
  position: absolute;
  top: -13px;
  left: 50%;
  width: 0;
  height: 0;
  border-left: 7px solid var(--accent);
  border-bottom: 7px solid transparent;
}

.dial__cap {
  font: 400 var(--fs-label) / 1.6 var(--mono);
  letter-spacing: 0.06em;
  color: var(--muted);
}

/* ---------- 主轨 / 侧轨（非对称 1fr/320px） ---------- */
.review-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  gap: var(--s6);
  align-items: start;
}

.review-main {
  min-width: 0;
  display: grid;
  gap: var(--s4);
}

.review-side {
  display: grid;
  gap: var(--s3);
  align-content: start;
}

/* ---------- 回执（kept/decayed 页级反馈） ---------- */
.receipt {
  display: grid;
  gap: var(--s1);
  justify-items: start;
  padding: var(--s3) var(--s4);
}

.receipt.kept {
  border-left: 3px solid var(--ok);
}

.receipt.decayed {
  border-left: 3px solid var(--warn);
}

.receipt__verdict {
  font: 900 var(--fs-body) / 1.4 var(--display);
}

.receipt.kept .receipt__verdict {
  color: var(--ok);
}

.receipt.decayed .receipt__verdict {
  color: var(--warn);
}

.relearn {
  margin-top: var(--s1);
}

/* ---------- 委托单链 / 杂项 ---------- */
.review-list {
  display: grid;
  gap: var(--s3);
}

.fail {
  color: var(--danger);
}

.loading {
  text-align: center;
  padding: var(--s4) 0;
}

.cta {
  margin-top: var(--s2);
}

/* ---------- ≤900：单列重排（非缩放） ---------- */
@media (max-width: 900px) {
  .review-page {
    gap: var(--s5);
  }

  .review-head {
    flex-direction: column;
    align-items: flex-start;
    gap: var(--s3);
  }

  .today-count {
    white-space: normal;
  }

  .review-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .dial__axis {
    gap: var(--s4);
  }
}
</style>
