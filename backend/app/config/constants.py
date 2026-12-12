"""业务参数冻结表（R8：全部服务端常量，不进 .env、不进任何设置接口，改了返回 SETTING_KEY_LOCKED #5）。

权威来源（逐条对账）：
- ops-design.md §2 参数默认值与锁死表（监测/提醒/遗忘基线/事件批次/上传限制）
- business-flows.md §7.1 养成常量表（exp/level/attributes/badges，D2 补值已重签）
- business-flows.md §8 复习调度基线序列
"""
from __future__ import annotations

from types import MappingProxyType
from typing import Final


# ---------- 遗忘曲线基线（PRD §5.4 原文锁死；flows §8） ----------
# 5m → 30m → 12h → 1d → 2d → 4d → 7d → 15d → 30d（封顶循环 30d）
FORGET_BASELINE_SECONDS: Final[tuple[int, ...]] = (
    5 * 60,           # 5m
    30 * 60,          # 30m
    12 * 3600,        # 12h
    1 * 86400,        # 1d
    2 * 86400,        # 2d
    4 * 86400,        # 4d
    7 * 86400,        # 7d
    15 * 86400,       # 15d
    30 * 86400,       # 30d（封顶）
)
FORGET_CAP_SECONDS: Final[int] = 30 * 86400  # 封顶循环 30d
# T-071：档位标签与 FORGET_BASELINE_SECONDS 逐位 1:1 对齐（review_task.baseline_interval 列）。
FORGET_BASELINE_LABELS: Final[tuple[str, ...]] = (
    "5m",
    "30m",
    "12h",
    "1d",
    "2d",
    "4d",
    "7d",
    "15d",
    "30d",
)

# AI 微调系数输出域（PRD §5.4，由 ai_core 决定；契约层校验用）
AI_ADJUST_MIN: Final[float] = 0.5
AI_ADJUST_MAX: Final[float] = 2.0

# ---------- 调度间隔（ops §3 定时任务） ----------
REVIEW_DISPATCH_INTERVAL_MIN: Final[int] = 5  # review_dispatch 自续扫描间隔
NOTICE_DISPATCH_INTERVAL_MIN: Final[int] = 1  # 督学 tick 间隔（ops §3：每分钟）；窗口/上限在模块层
AGENT_CYCLE_INTERVAL_MIN: Final[int] = 10     # S2 agent_cycle 智能体影子循环自续间隔（A 轨 · S2 增补）

# B 轨 17 键单（docs/param-freeze-check.md 附录签字键单；S3 policy_rule 准入闸依据）。
# 本体=键名登记面（非业务参数值），常量定义区=mon-grade-single-source 豁免区。
B_TRACK_KEYS: Final[frozenset[str]] = frozenset(
    {
        "FORGET_BASELINE_SECONDS", "FORGET_CAP_SECONDS", "FORGET_BASELINE_LABELS",
        "AI_ADJUST_MIN", "AI_ADJUST_MAX",
        "IDLE_MS", "STRONG_MS", "SWITCH_TAB_IMMEDIATE",
        "HINT_COOLDOWN_MS", "STRONG_COOLDOWN_MS", "HINT_TEXTS", "STRONG_DEGRADE_REASON",
        "NOTIFY_REVIEW_DUE_IMMEDIATE", "NOTIFY_SUPERVISE_TIMES",
        "NOTIFY_SUPERVISE_WHEN_ZERO_MINUTES", "NOTIFY_DAILY_TOTAL_MAX",
        "CHECK_TURN_MAX",
    }
)

# ---------- 自动备份（T-104；ops §6 滚动 7 份；偏差登记：任务字面 .db 裸文件，.db.gz 未采纳） ----------
BACKUP_MAX_KEEP: Final[int] = 7               # daily 与 preclear 两池各自滚动保留份数
SOFT_DELETE_WINDOW_DAYS: Final[int] = 30      # 软删恢复窗口（契约 §11 restore；D2 决策）
BACKUP_FIRE_HOUR: Final[int] = 3              # 每日 03:00 上海时区起射线（ops §6「03:10 前」）
BACKUP_JITTER_MAX_S: Final[int] = 300         # 03:00±5min 抖动窗口（确定性抖动）
BACKUP_HEALTH_MAX_H: Final[int] = 36          # T-106 backup warning：超 36h 未成功
HEALTH_PRINT_INTERVAL_S: Final[int] = 600     # T-106 控制台摘要周期（ops §8 D6 定值 10min）

# ---------- 监测参数（ops §2，D1 定值） ----------
IDLE_MS: Final[int] = 180_000            # 弱失焦：3 分钟零操作 → L1 小提示
STRONG_MS: Final[int] = 300_000          # 强失焦：5 分钟零操作 → L2 强介入
SWITCH_TAB_IMMEDIATE: Final[bool] = True  # 切走（switch_tab）立即 → L2
HINT_COOLDOWN_MS: Final[int] = 600_000       # L1 提示冷却 10 分钟
STRONG_COOLDOWN_MS: Final[int] = 1_800_000   # L2 强介入冷却 30 分钟
STRONG_MAX_PER_DAY: Final[int] = 4          # 强介入同一日最多 4 次

# ---------- 介入文案组（T-082 rule 3a / T-085 消费；唯一定值来源=本表，前端不得自造文案） ----------
# L1 小提示（hint）文案轮换组——语气中性不贬义（T-088 词表基线）、不打断（toast 3s 消失）。
HINT_TEXTS: Final[tuple[str, ...]] = (
    "回来啦——给当前小点一分钟，先动手做第一步",
    "专注小提示：呼吸一下，从刚才停下的地方继续",
    "小步走起：把注意力放回正在学的内容，1 分钟就好",
)
# L2 降级文案（R1-B8：AI 失败→本地阈值执行 popup；reason 下发）
STRONG_DEGRADE_REASON: Final[str] = "AI 暂不可用，先按常规策略弹窗拉回"

# ---------- 提醒频率（ops §2，D3 锁死） ----------
NOTIFY_REVIEW_DUE_IMMEDIATE: Final[int] = 1        # 到期复习：即时 1 条
NOTIFY_SUPERVISE_TIMES: Final[tuple[str, ...]] = ("10:00", "20:00")
NOTIFY_SUPERVISE_WHEN_ZERO_MINUTES: Final[bool] = True  # 仅当"当日学习分钟=0"
NOTIFY_DAILY_TOTAL_MAX: Final[int] = 4             # 每日站内+Push 合计 ≤4 条

# ---------- 事件批次与上传（ops §2） ----------
EVENT_BATCH_MAX: Final[int] = 200                  # 单批事件上限 200 条/批
EVENT_TS_WINDOW_S: Final[int] = 3600               # T-081 rule 2c：ts 超出 now±1h → 丢弃计 dropped
EVENT_META_VALUE_MAX: Final[int] = 500             # T-081 rule 2d：meta 值长度 ≤500 字符
EVENT_DEDUP_WINDOW_S: Final[int] = 24 * 3600       # T-081 rule 4：batch_id 幂等窗口（契约 §13）
FRONT_FLUSH_INTERVAL_MS: Final[int] = 5_000        # 前端 5s 一发
FRONT_FLUSH_SIZE: Final[int] = 20                  # 或 20 条一发
PDF_MAX_BYTES: Final[int] = 20 * 1024 * 1024       # PDF ≤20MB（error #15 FILE_TOO_LARGE）
DOC_CONTENT_MAX_CHARS: Final[int] = 50_000         # 解析文本截断（flows §4：content 截 50k 字）
GOAL_ACTIVE_QUOTA: Final[int] = 50                  # active 目标配额（error #45 GOAL_LIMIT，error-handling §2）
KB_ACTIVE_QUOTA: Final[int] = 20                    # 未软删知识库配额（error #46 KB_LIMIT，error-handling §2）
UPLOAD_ALLOWED_KINDS: Final[tuple[str, ...]] = ("pdf", "note", "link")  # 仅 PDF/笔记/链接（error #14 UNSUPPORTED_FILE_TYPE）

# ---------- 媒体失败降级文案（T-043 rule 4，前后端唯一定值来源） ----------
MEDIA_DEGRADE_NOTICE: Final[str] = "内容生成失败，可重试；不影响其他学习"

# ---------- 答疑（T-044；interaction-spec §5 ＋ AC-008-2） ----------
QA_SUGGEST_KB_LIMIT: Final[int] = 5   # OUT_OF_KB_SCOPE 建议库条数上限（建议切换/新建）
QA_QUESTION_MAX: Final[int] = 2_000   # q 长度上限（契约 §5 query q:str(≤2000)——B17.9）
QA_PROMPT_CTX_MAX: Final[int] = 2_000  # 送 LLM 的讲解原文节选字符上限（疑答上下文）
QA_CONTENT_MAX: Final[int] = 2_000    # ai_conversation.content 截断阈值（rule 4「同 T-022」）
QA_TAIL_KEEP: Final[int] = 1_500      # 截断后保留尾部字符数（T-022 落库形态）

# ---------- 检域（05-checking-domain；interaction-spec §6） ----------
CHECK_TURN_MAX: Final[int] = 2_000    # turns body content 长度上限（契约 §6 str(1..2000)——B17）

# ---------- 养成常量（flows §7.1，唯一权威，实现期不得自行发明） ----------
EXP_PER_POINT: Final[int] = 10      # 每掌握 1 个小点 +10
EXP_PER_KEEP: Final[int] = 2        # 复习 kept +2；decayed 不扣

# L2~L10 累计 exp 阈值表（D2 补值，已重新签字）
LEVEL_THRESHOLDS: Final[tuple[int, ...]] = (100, 250, 500, 900, 1400, 2000, 2800, 3800, 5000)
MAX_LEVEL: Final[int] = 10          # L10 封顶 progress=1

MEMORY_PER_POINT: Final[int] = 2    # memory = min(100, 掌握小点数 × 2)
LOGIC_PER_QUIZ: Final[int] = 4      # logic  = min(100, quiz 模式检通过次数 × 4)
FOCUS_PER_DAY: Final[int] = 5       # focus  = min(100, 连续有学习记录天数 × 5)
ATTRIBUTE_MAX: Final[int] = 100

# 8 枚徽章触发条件（badges 里程碑，去重只增不减）
BADGE_RULES: Final[MappingProxyType] = MappingProxyType(
    {
        "first_master": "首次掌握 1 个小点",
        "master_10": "累计掌握 10 个小点",
        "master_50": "累计掌握 50 个小点",
        "master_100": "累计掌握 100 个小点",
        "streak_7": "连续 7 天有学习记录（learning_record day 口径）",
        "check_pass_50": "累计检通过 50 次",
        "review_keep_20": "复习 kept 累计 20 次",
        "goal_done": "首个目标 status=done",
    }
)


def level_progress(exp: int) -> tuple[int, float]:
    """按阈值表推导 (level, progress)。规则原文：progress=(exp-prev)/(next-prev)，L10 封顶 progress=1。"""
    if exp < 0:
        raise ValueError("exp 不能为负")
    level = 1
    prev = 0
    for idx, threshold in enumerate(LEVEL_THRESHOLDS, start=2):
        if exp < threshold:
            return idx - 1, round((exp - prev) / (threshold - prev), 4)
        prev = threshold
        level = idx
    return MAX_LEVEL, 1.0  # L10 封顶
