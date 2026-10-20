"""红线扫描（T-014 规则 2；constitution 一.5/一.6、二.5）。

禁令（任务口径三条 + 落点范围）：
1. 监听非回环地址——出现 `0.0.0.0`；
2. 前端/后端源码硬编码密钥——`api_key/secret/token` 直接赋字符串值（密钥只准进 .env）；
3. `console.log` 打印 token——日志/控制台泄密。

定域规则段（T-030 规则 2；02-ding-domain.md，constitution 对定域门禁）：
4. ding-llm-no-schema——定域 AI 决策点①②③（diagnostics/decompose）`call_llm` 调用
   必须带 `schema=`（AST 级检查，缺即命中；constitution 二.3 结构化校验强制）。
   豁免 `stream=True` 流式散文调用（T-044 答疑非判定面，无结构化输出语义）；
5. ding-admin-in-business——定域业务代码出现 `admin_*` 调用（data 层：admin 入口仅限测试）；
6. ding-api-userid-face——定域 router/schema 的 API 面出现 `user_id` 输入参数
   （identity 只想来自签名 cookie，租户恒 LOCAL，security §2）；
7. ding-db-secret——定域 SQL 写路径携密钥载荷列（密钥不落库，security §2/constitution 二.8）；
8. ding-error-naming——错误码枚举出现 `ERROR_001` 式命名（枚举=表序号名，constitution 一.12）。

业务源码范围扫描；测试与桩文件豁免（其假 key 正是为被测代码服务）。
退出码：0=0 命中；1=有命中（打印 file:line:片段）。
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

SCAN_DIRS = [
    REPO_ROOT / "backend" / "app",
    REPO_ROOT / "frontend" / "src",
    REPO_ROOT / "frontend" / "public",
]
FILE_GLOBS = ("*.py", "*.ts", "*.js", "*.vue", "*.bat")

RULES = [
    ("wildcard-bind", re.compile(r"0\.0\.0\.0")),
    (
        "hardcoded-secret",
        re.compile(r"(api_key|apikey|secret|token)\s*[:=]\s*[\"'][A-Za-z0-9+/_\-]{16,}[\"']", re.IGNORECASE),
    ),
    ("console-log-token", re.compile(r"console\.log\s*\(.*token", re.IGNORECASE)),
]

# --------------------------------------------------------------------------- #
# 定域规则段（T-030）：诊断+拆解+计划四个模块 + decompose 任务体
# --------------------------------------------------------------------------- #
DING_MODULES = (
    REPO_ROOT / "backend" / "app" / "modules" / "diagnostics",
    REPO_ROOT / "backend" / "app" / "modules" / "goals",
    REPO_ROOT / "backend" / "app" / "modules" / "plans",
    REPO_ROOT / "backend" / "app" / "modules" / "points",
    REPO_ROOT / "backend" / "app" / "jobs" / "tasks",
)

DING_ADMIN_RE = re.compile(r"admin_(q|q_one|execute|scalar)\(")
DING_API_RE = re.compile(r"\bdef\s+\w+\([^)]*\buser_id\s*:")
DING_DB_SECRET_RE = re.compile(
    r"(INSERT\s+INTO\s+\w+|UPDATE\s+\w+)[^\"']*\b(api_key|secret|token)\b", re.IGNORECASE
)
DING_ERROR_NAMING_RE = re.compile(r"^(ERROR_\d+|CODE_\d+|E_\d+)[ \t]*[:=]")
DING_API_FILE_SUFFIX = re.compile(r"(router|schema)\.py$")

# 注释/文档自述行豁免前缀（ding 段沿用基础段口径）
_SKIP_PREFIX = ("#", "//", "*", "<!--")

# --------------------------------------------------------------------------- #
# 定域规则段（T-038）：知识域（03-knowledge-domain.md，constitution 一.4/一.11、二.5/二.7）
# --------------------------------------------------------------------------- #
KN_SERVICE = REPO_ROOT / "backend" / "app" / "modules" / "kbs" / "service.py"
KN_FILESTORE = REPO_ROOT / "backend" / "app" / "core" / "filestore.py"
KN_LLM = REPO_ROOT / "backend" / "app" / "ai_core" / "llm.py"
KN_LOG_SCAN_FILES = (
    KN_SERVICE,
    REPO_ROOT / "backend" / "app" / "core" / "filestore.py",
    REPO_ROOT / "backend" / "app" / "jobs" / "tasks" / "parse_doc.py",
    REPO_ROOT / "backend" / "app" / "jobs" / "tasks" / "expand_doc.py",
)
KN_BODY_LOG_RE = re.compile(r"\b(print|logger|logging)\b.*\b(content|full_text|body)\b", re.IGNORECASE)
KN_USER_PATH_RE = re.compile(r"def\s+save_upload\s*\([^)]*\b(filename|title|original[_a-z]*)\b", re.IGNORECASE)


def scan_knowledge() -> list[str]:
    """knowledge 段（T-038）：4 条定域红线探测器（T-036 行为面测试配合）。"""
    hits: list[str] = []

    def _read(p: Path) -> str:
        return p.read_text(encoding="utf-8", errors="ignore") if p.exists() else ""

    # kn-pdf-doublecheck：扩展名白名单+魔数双检（白名单不可被内容嗅探替代/不可绕过）
    svc = _read(KN_SERVICE)
    if KN_SERVICE.exists():
        has_ext = re.search(r'endswith\(["\']\.pdf["\']\)', svc) is not None
        has_magic = re.search(r'startswith\(b["\']%PDF-["\']\)', svc) is not None
        if not (has_ext and has_magic):
            hits.append("kn-pdf-doublecheck: kbs/service.py: PDF 双检缺失（ext 白名单+magic 需并存）")

    # kn-uuid-upload：上传文件名必须 uuid 化；save_upload 禁收用户可控文件名参数；
    # resolve 必须拒绝 `..`（路径穿越防线）
    fs = _read(KN_FILESTORE)
    if KN_FILESTORE.exists():
        if "uuid.uuid4()" not in fs:
            hits.append("kn-uuid-upload: core/filestore.py: save_upload 必须 uuid 化落盘")
        if KN_USER_PATH_RE.search(fs):
            hits.append("kn-user-path: core/filestore.py: save_upload 签名携带用户可控文件名")
        if re.search(r'def\s+resolve\s*\([^)]*\)[^"\'`]*["\']\.\.["\']', fs) is None and '..' not in fs:
            hits.append("kn-traversal-guard: core/filestore.py: resolve 未拒绝 `..` 穿越段")

    # kn-llm-wrap：AI 用户输入必须经 wrap_user_data 包裹（llm build 统一层，security §6）
    llm_text = _read(KN_LLM)
    if KN_LLM.exists():
        if "wrap_user_data(" not in llm_text:
            hits.append("kn-llm-wrap: ai_core/llm.py: 用户输入未过 wrap_user_data 包裹层")

    # kn-body-in-log：正文/全文不得进日志（无密钥/正文入日志红线）
    for f in KN_LOG_SCAN_FILES:
        if not f.exists():
            continue
        text = _read(f)
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(_SKIP_PREFIX):
                continue
            if KN_BODY_LOG_RE.search(stripped):
                rel = _rel(f)
                hits.append(f"kn-body-in-log: {rel}:{i}: {stripped[:100]}")
    return hits


# --------------------------------------------------------------------------- #
# 学域规则段（T-048）：04-learning-domain.md（constitution 一.16/一.6、二.5/二.7）
# --------------------------------------------------------------------------- #
LEARN_IDEMPOTENT_FILE = REPO_ROOT / "backend" / "app" / "core" / "idempotent.py"
LEARN_SERVICE_FILE = REPO_ROOT / "backend" / "app" / "modules" / "points" / "service.py"
LEARN_QA_FILE = REPO_ROOT / "backend" / "app" / "modules" / "points" / "qa.py"
LEARN_MEDIA_FILE = REPO_ROOT / "backend" / "app" / "jobs" / "tasks" / "gen_media.py"
LEARN_FRONT_CONTENT = (
    REPO_ROOT / "frontend" / "src" / "components" / "lesson" / "ContentBlock.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "lesson" / "MediaCard.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "lesson" / "LearnDoneBar.vue",
    REPO_ROOT / "frontend" / "src" / "pages" / "Learn.vue",
)
LEARN_FRONT_CHAT = (
    REPO_ROOT / "frontend" / "src" / "components" / "common" / "SSEChat.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "common" / "AsyncPlaceholder.vue",
)

ANIM_KEYWORD_RE = re.compile(r"(?i)\bkeyframes\b")
ANIM_CSS_RE = re.compile(r"(?i)\banimation\s*:(?!\s*['\"])")  # 排除 TS 对象键 `animation: "…"`
KEYFRAMES_NAME_RE = re.compile(r"@keyframes\s+([A-Za-z_-]+)")


def _read_source(p: Path) -> str:
    return p.read_text(encoding="utf-8-sig", errors="ignore") if p.exists() else ""


def _rel(p: Path) -> str:
    """诊断用相对路径（注入的 tmp 文件在仓库外时回退绝对路径）。"""
    try:
        return p.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(p)


def _load_idempotent():
    """按路径加载注册表常量（脚本不做包导入，维持零依赖）。"""
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("idempotent", LEARN_IDEMPOTENT_FILE)
    if spec is None or spec.loader is None:  # pragma: no cover
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclass 处理需可回查模块命名空间
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop(spec.name, None)
    return module


def _func_source(tree: ast.AST, name_hint: str) -> list[str]:
    """收集名字含 name_hint 的函数（async def/def）的 unparsed 源片。"""
    chunks: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and name_hint in node.name:
            try:
                chunks.append(ast.unparse(node))
            except Exception:  # pragma: no cover - unparse 兜底
                chunks.append("")
    return chunks


def scan_lesson() -> list[str]:
    """学域段（T-048）：GET lesson 幂等注册、读路径不 await 生成、越界零落库、
    内容区零动效、chat 组件动效白名单（仅光标 blink 参照）、密钥不入 prompt/生成面。"""
    hits: list[str] = []

    # 1) learn-side-effect-registry：GET lesson 幂等副作用必须注册（“仅清单内条目”）
    if not LEARN_IDEMPOTENT_FILE.exists():
        hits.append(
            f"learn-side-effect-registry: {_rel(LEARN_IDEMPOTENT_FILE)}: 注册表文件缺失"
        )
    else:
        mod = _load_idempotent()
        sides = getattr(mod, "IDEMPOTENT_SIDES", None)
        lesson_keys = getattr(mod, "LESSON_SIDE_KEYS", None)
        if sides is None or lesson_keys is None:
            hits.append(
                f"learn-side-effect-registry: {_rel(LEARN_IDEMPOTENT_FILE)}: "
                "IDEMPOTENT_SIDES/LESSON_SIDE_KEYS 常量缺失"
            )
        else:
            keys = {s.key for s in sides}
            for need in (
                "lesson-status-implicit-migrate",
                "lesson-enqueue-gen-text",
                "lesson-enqueue-media",
            ):
                if need not in keys or need not in lesson_keys:
                    hits.append(
                        f"learn-side-effect-registry: {_rel(LEARN_IDEMPOTENT_FILE)}: "
                        f"GET lesson 副作用未注册 {need}"
                    )
            # 未登记的 lesson- 前缀条目 = 越权副作用（先补 interaction-spec §5 再进清单）
            for unknown in sorted(keys - set(lesson_keys)):
                if unknown.startswith("lesson-"):
                    hits.append(
                        f"learn-side-effect-registry: {_rel(LEARN_IDEMPOTENT_FILE)}: "
                        f"lesson- 前缀副作用未登记入 LESSON_SIDE_KEYS: {unknown}"
                    )

    # 2) learn-read-no-media-gen：get_lesson 读路径不得阻塞式 await 生成（enqueue 幂等副作用除外）
    svc_text = _read_source(LEARN_SERVICE_FILE)
    if not LEARN_SERVICE_FILE.exists():
        hits.append("learn-read-no-media-gen: modules/points/service.py: 文件缺失")
    else:
        for src in _func_source(ast.parse(svc_text), "get_lesson"):
            if "await handle_gen_" in src:
                hits.append(
                    "learn-read-no-media-gen: modules/points/service.py: "
                    "get_lesson 读路径 await 媒体/文本生成（生成必须异步，正文不被阻塞）"
                )

    # 3) learn-qa-outscope-write-guard：越界回执函数内零落库（OUT_OF_KB_SCOPE 不写会话行）
    if not LEARN_QA_FILE.exists():
        hits.append("learn-qa-outscope-write-guard: modules/points/qa.py: 文件缺失")
    else:
        for src in _func_source(ast.parse(_read_source(LEARN_QA_FILE)), "out_of_scope"):
            if "INSERT INTO" in src or "_insert_row(" in src:
                hits.append(
                    "learn-qa-outscope-write-guard: modules/points/qa.py: "
                    "越界回执路径出现会话写入调用（OUT_OF_KB_SCOPE 零落库）"
                )

    # 4) learn-content-no-anim：学习页内容区（课件/媒体卡/底栏/页面）零动效（红线一.6）
    for f in LEARN_FRONT_CONTENT:
        if not f.exists():
            hits.append(f"learn-content-no-anim: {_rel(f)}: 文件缺失")
            continue
        for i, line in enumerate(_read_source(f).splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("<!--") or stripped.startswith("*"):
                continue
            if ANIM_KEYWORD_RE.search(stripped) or ANIM_CSS_RE.search(stripped):
                hits.append(
                    f"learn-content-no-anim: {_rel(f)}: {i}: {stripped[:100]}"
                )

    # 5) learn-chat-anim-allowlist：通用对话/占位组件仅光标 blink 参照放行
    for f in LEARN_FRONT_CHAT:
        if not f.exists():
            hits.append(f"learn-chat-anim-allowlist: {_rel(f)}: 文件缺失")
            continue
        text = _read_source(f)
        names = set(KEYFRAMES_NAME_RE.findall(text))
        bad_names = sorted(n for n in names if "blink" not in n.lower())
        if bad_names:
            hits.append(
                f"learn-chat-anim-allowlist: {_rel(f)}: "
                f"动效白名单外 @keyframes: {', '.join(bad_names)}（仅光标 blink 参照放行）"
            )
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("//") or stripped.startswith("*"):
                continue
            if ANIM_CSS_RE.search(stripped) and "blink" not in stripped.lower():
                hits.append(
                    f"learn-chat-anim-allowlist: {_rel(f)}: {i}: {stripped[:100]}"
                )

    # 6) learn-secret-no-prompt：问答/生成 prompt 组装面不接密钥载荷字样
    #    （不含独立 `token` 词——SSE 流式帧 `event: token` 与密钥组词破坏性撞名）
    SECRET_FACE_RE = re.compile(r"(?i)\b(api[_-]?key|apikey|secret|password|private[_-]?key)\b")
    for f in (LEARN_QA_FILE, LEARN_MEDIA_FILE):
        if not f.exists():
            hits.append(f"learn-secret-no-prompt: {_rel(f)}: 文件缺失")
            continue
        tree = ast.parse(_read_source(f))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if SECRET_FACE_RE.search(node.value):
                    hits.append(
                        f"learn-secret-no-prompt: {_rel(f)}: "
                        f"prompt/生成面字符串携带密钥载荷字样: {node.value[:60]}"
                    )
    return hits


# --------------------------------------------------------------------------- #
# 检域规则段（T-059）：05-checking-domain.md（constitution 一.7/一.15、二.11）
# --------------------------------------------------------------------------- #
CHECK_DIR = REPO_ROOT / "backend" / "app" / "modules" / "check"
CHECK_COMPLETE_FILE = CHECK_DIR / "complete.py"
CHECK_SCHEMA_FILE = CHECK_DIR / "schema.py"
CHECK_TURNS_FILE = CHECK_DIR / "turns.py"
CHECK_JUDGE_PROMPT = REPO_ROOT / "backend" / "app" / "ai_core" / "prompts" / "judge.txt"
CHECK_FRONT_GAMBLE = (
    REPO_ROOT / "frontend" / "src" / "components" / "check" / "ModeShell.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "check" / "QuizMode.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "check" / "SocraticMode.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "check" / "FeynmanMode.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "check" / "GameMode.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "check" / "ResultPanel.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "minigame" / "MiniGame.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "minigame" / "QuizFruit.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "minigame" / "MatchPair.vue",
    REPO_ROOT / "frontend" / "src" / "pages" / "Check.vue",
)
JUDGE_SIGNALS_SENTENCE = "必须输出 judge_signals 四字段与 judge_summary"
CHK_LP_UPDATE_RE = re.compile(r"UPDATE\s+learning_point\b", re.IGNORECASE)
CHK_GAMBLE_RE = re.compile(r"积分|金币|银币|经验值|排行榜")
CHK_HINT_SETTINGS_RE = re.compile(r"settings\.[^\s(]*hint|hint[^\s(]*settings\.", re.IGNORECASE)
CHK_HINT_CONST_REDEF_RE = re.compile(r"^_?HINT_COOLDOWN_MS\s*=")


def scan_check() -> list[str]:
    """检域段（T-059）：判定必经 schema+judge_summary 可查、迁移单点白名单、
    judge_signals 三重闸、四模式零数值激励、hint 冷却取常量表。"""
    hits: list[str] = []

    # 1) chk-judge-schema：判定必经结构化 schema + judge_summary 落库可查（二.3/二.11）
    if not CHECK_COMPLETE_FILE.exists():
        hits.append(f"chk-judge-schema: {_rel(CHECK_COMPLETE_FILE)}: 文件缺失")
    else:
        done = _read_source(CHECK_COMPLETE_FILE)
        if "schema=JudgeResult" not in done:
            hits.append(
                "chk-judge-schema: backend/app/modules/check/complete.py: "
                "judge 调用缺 schema=JudgeResult（判定必经结构化校验）"
            )
        summary_persisted = "judge_summary" in done and (
            "UPDATE check_session" in done or "INSERT INTO" in done
        )
        if not summary_persisted:
            hits.append(
                "chk-judge-schema: backend/app/modules/check/complete.py: "
                "judge_summary 未落库可查（结果页依据小字依赖）"
            )

    # 2) chk-migrate-whitelist：检域 LP 状态迁移必须经 status_machine.update_lp_status
    #    （T-054 白名单单点；绕开即非法边无守卫）
    for f in sorted(CHECK_DIR.glob("*.py")) if CHECK_DIR.exists() else []:
        if is_exempt(f) or f == CHECK_SCHEMA_FILE:
            continue
        for i, line in enumerate(_read_source(f).splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if CHK_LP_UPDATE_RE.search(stripped):
                hits.append(f"chk-migrate-whitelist: {_rel(f)}:{i}: {stripped[:100]}")

    # 3) chk-signals-triple：四字段缺失不 mastered 的三重闸齐备
    tripped: list[str] = []
    if not CHECK_JUDGE_PROMPT.exists():
        tripped.append(f"judge prompt 文件缺失 {_rel(CHECK_JUDGE_PROMPT)}")
    elif JUDGE_SIGNALS_SENTENCE not in _read_source(CHECK_JUDGE_PROMPT):
        tripped.append(f"judge prompt 缺断言句「{JUDGE_SIGNALS_SENTENCE}」")
    if not CHECK_SCHEMA_FILE.exists():
        tripped.append(f"schema 文件缺失 {_rel(CHECK_SCHEMA_FILE)}")
    else:
        sch = _read_source(CHECK_SCHEMA_FILE)
        if "class JudgeSignalsOut" not in sch:
            tripped.append("JudgeSignalsOut 定义缺失（consistency/recall_completeness 必须 Optional 前端可判缺口）")
        else:
            head = sch.split("class JudgeSignalsOut", 1)[1]
            for field in ("consistency", "recall_completeness"):
                if not re.search(rf"{field}\s*:\s*Optional", head):
                    tripped.append(f"JudgeSignalsOut.{field} 非 Optional（缺信号重试/#28 闸需要 Optional 面）")
    if not CHECK_COMPLETE_FILE.exists() or "JUDGE_SIGNAL_MISSING" not in _read_source(CHECK_COMPLETE_FILE):
        tripped.append("complete 缺 #28 JUDGE_SIGNAL_MISSING 收口")
    for t in tripped:
        hits.append(f"chk-signals-triple: {t}")

    # 4) chk-no-gamification：四模式组件/游戏零积分货币数值激励（红线一.7；仅对错反馈）
    for f in CHECK_FRONT_GAMBLE:
        if not f.exists():
            hits.append(f"chk-no-gamification: {_rel(f)}: 文件缺失")
            continue
        for i, line in enumerate(_read_source(f).splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(("//", "*", "<!--")):
                continue
            if CHK_GAMBLE_RE.search(stripped):
                hits.append(f"chk-no-gamification: {_rel(f)}:{i}: {stripped[:100]}")

    # 5) chk-hint-cooldown-const：hint 冷却取 ops §2 常量表（R8 不可配、不字面量重定义）
    if not CHECK_TURNS_FILE.exists():
        hits.append(f"chk-hint-cooldown-const: {_rel(CHECK_TURNS_FILE)}: 文件缺失")
    else:
        turns_src = _read_source(CHECK_TURNS_FILE)
        if "HINT_COOLDOWN_MS" not in turns_src:
            hits.append(
                "chk-hint-cooldown-const: backend/app/modules/check/turns.py: "
                "HINT_COOLDOWN_MS 未引自 core.constants（冷却不可配）"
            )
        for i, line in enumerate(turns_src.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if CHK_HINT_SETTINGS_RE.search(stripped) or CHK_HINT_CONST_REDEF_RE.match(stripped):
                hits.append(f"chk-hint-cooldown-const: {_rel(CHECK_TURNS_FILE)}:{i}: {stripped[:100]}")
    return hits


# --------------------------------------------------------------------------- #
# 记录/养成域规则段（T-066）：06-records-domain.md（constitution 一.7、二.9）
# 经济系统自检：扭蛋/抽奖/货币化 0 命中、exp 故障隔离有测试、常量表 R8 不可 env 覆盖、
# 单人本地无对战场面（对战/排名字符串 0 出现于域源）。
# --------------------------------------------------------------------------- #
REC_BACKEND_DIRS = (
    REPO_ROOT / "backend" / "app" / "modules" / "records",
    REPO_ROOT / "backend" / "app" / "modules" / "achievement",
)
REC_CONSTANTS_FILE = REPO_ROOT / "backend" / "app" / "config" / "constants.py"
REC_EXP_ISOLATION_TEST = REPO_ROOT / "backend" / "tests" / "test_achievement.py"
REC_FRONT_FILES = (
    REPO_ROOT / "frontend" / "src" / "services" / "records.ts",
    REPO_ROOT / "frontend" / "src" / "pages" / "Records.vue",
    REPO_ROOT / "frontend" / "src" / "pages" / "Achieve.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "records" / "MetricCard.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "records" / "TrendLine.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "achievement" / "LevelRing.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "achievement" / "BadgeWall.vue",
)
REC_MONETIZE_RE = re.compile(
    r"扭蛋|抽奖|付费|充值|打赏|红包|商城|lottery|gacha|casino|gambl|paywall|purchase|checkout",
    re.IGNORECASE,
)
REC_PVP_RE = re.compile(
    r"对战|排名|排位|排行|超越|第一名|冠军|leaderboard|\b(?:pvp|versus|rank(?:ed|s|ing)?)\b",
    re.IGNORECASE,
)
# flows §7.1 唯一权威常量（缺失或出现 env 覆盖面任一即亮灯）
REC_GAMIFY_CONSTANTS = (
    "EXP_PER_POINT",
    "EXP_PER_KEEP",
    "LEVEL_THRESHOLDS",
    "MEMORY_PER_POINT",
    "LOGIC_PER_QUIZ",
    "FOCUS_PER_DAY",
    "ATTRIBUTE_MAX",
    "BADGE_RULES",
)


def _rec_scan_files() -> list[tuple[Path, str]]:
    files: list[tuple[Path, str]] = []
    for d in REC_BACKEND_DIRS:
        if not d.exists():
            continue
        for py in sorted(d.rglob("*.py")):
            if is_exempt(py):
                continue
            files.append((py, _read_source(py)))
    for f in REC_FRONT_FILES:
        if f.exists():
            files.append((f, _read_source(f)))
    return files


def scan_records() -> list[str]:
    """记录/养成段（T-066）：无扭蛋/抽奖/货币化、无 PvP 文案、exp 隔离有测试、
    养成常量表 R8 不可 env 覆盖（flows §7.1 常量改值走代码+台账路径）。"""
    hits: list[str] = []

    # 1) rec-no-gacha-monetize / 2) rec-no-pvp-words：域源文本扫描（注释自述豁免）
    for f, text in _rec_scan_files():
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(_SKIP_PREFIX):
                continue
            if REC_MONETIZE_RE.search(stripped):
                hits.append(f"rec-no-gacha-monetize: {_rel(f)}:{i}: {stripped[:100]}")
            if REC_PVP_RE.search(stripped):
                hits.append(f"rec-no-pvp-words: {_rel(f)}:{i}: {stripped[:100]}")
    for d in REC_BACKEND_DIRS:
        if not d.exists():
            hits.append(f"rec-no-gacha-monetize: {_rel(d)}: 模块目录缺失")

    # 3) rec-exp-isolation-tested：exp 故障隔离断言（学习/记录账不连坐）必须有测试
    if not REC_EXP_ISOLATION_TEST.exists():
        hits.append(f"rec-exp-isolation-tested: {_rel(REC_EXP_ISOLATION_TEST)}: 隔离测试文件缺失")
    else:
        iso_text = _read_source(REC_EXP_ISOLATION_TEST)
        if "def test_exp_failure" not in iso_text:
            hits.append(
                f"rec-exp-isolation-tested: {_rel(REC_EXP_ISOLATION_TEST)}: 缺 test_exp_failure* 用例"
            )
        if "rec_rows" not in iso_text:
            hits.append(
                f"rec-exp-isolation-tested: {_rel(REC_EXP_ISOLATION_TEST)}: 缺记录账不受影响的断言"
            )

    # 4) rec-const-cannot-env：养成常量表在位（flows §7.1 权威）且不可 env 覆盖
    if not REC_CONSTANTS_FILE.exists():
        hits.append(f"rec-const-cannot-env: {_rel(REC_CONSTANTS_FILE)}: 常量表文件缺失")
    else:
        const_text = _read_source(REC_CONSTANTS_FILE)
        for name in REC_GAMIFY_CONSTANTS:
            if not re.search(rf"^{name}\b", const_text, re.MULTILINE):
                hits.append(f"rec-const-cannot-env: {_rel(REC_CONSTANTS_FILE)}: 常量缺失 {name}")
        for i, line in enumerate(const_text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#") or not stripped:
                continue
            if re.search(r"os\.(getenv|environ)|load_dotenv|settings\.[a-z_]+", stripped):
                hits.append(f"rec-const-cannot-env: {_rel(REC_CONSTANTS_FILE)}:{i}: {stripped[:100]}")
    return hits


def is_exempt(path: Path) -> bool:
    parts = {p.lower() for p in path.parts}
    if "node_modules" in parts or "dist" in parts or "__pycache__" in parts:
        return True
    name = path.name.lower()
    return ".test." in name or name.startswith("test_")


# --------------------------------------------------------------------------- #
# 复习域规则段（T-076）：07-review-domain.md（constitution 一.15/一.17、二.9）
# AC-014 异常面自检：每码断言（#32/#33/#21/#1）、ai_adjust clamp [0.5,2.0]、
# 逾期任务仍可完成（不惩罚性删除）、迁移边 §4 矩阵比对、逾期焦虑词（「落后」）
# 域源 0 命中（注释自述豁免，口径同 rec 段）。
# --------------------------------------------------------------------------- #
REVIEW_MODULE_DIR = REPO_ROOT / "backend" / "app" / "modules" / "review"
REVIEW_JOB_FILES = (
    REPO_ROOT / "backend" / "app" / "jobs" / "tasks" / "review_schedule.py",
    REPO_ROOT / "backend" / "app" / "jobs" / "tasks" / "review_dispatch.py",
)
REVIEW_TEST_FILE = REPO_ROOT / "backend" / "tests" / "test_review.py"
REVIEW_CONSTANTS_FILE = REPO_ROOT / "backend" / "app" / "config" / "constants.py"
STATUS_MACHINE_FILE = REPO_ROOT / "backend" / "app" / "core" / "status_machine.py"
REVIEW_FRONT_FILES = (
    REPO_ROOT / "frontend" / "src" / "services" / "review.ts",
    REPO_ROOT / "frontend" / "src" / "pages" / "Review.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "review" / "ReviewCard.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "review" / "SelfReport.vue",
    REPO_ROOT / "frontend" / "src" / "components" / "review" / "UpcomingBar.vue",
)
REVIEW_SKIP_PREFIX = ("#", "//", "*", "/*", "<!--")
# §4 矩阵（T-076 rule 3）：复习域只允许写这三个目标的迁移
# （dispatch 已掌握→需复习 / kept 需复习→已掌握 / decayed 需复习→需复习 自环）
REVIEW_MIGRATE_WHITELIST = ("已掌握", "需复习")
REVIEW_MATRIX_EDGES = (("已掌握", "需复习"), ("需复习", "已掌握"), ("需复习", "需复习"))
REV_ERROR_CODES = (
    "REVIEW_TASK_NOT_FOUND",
    "REVIEW_TASK_ALREADY_DONE",
    "AI_UNAVAILABLE",
    "VALIDATION_ERROR",
)
REV_ANXIETY_RE = re.compile(r"落后")  # 逾期焦虑词权威扫描面（T-076 rule 3）
REV_LP_UPDATE_RE = re.compile(r"\bupdate_lp_status\s*\(")
REV_LP_LITERAL_RE = re.compile(r"\bupdate_lp_status\s*\(\s*.*?,\s*[\"']([^\"']+)[\"']")
REV_STATUS_UPDATE_RE = re.compile(
    r"UPDATE\s+learning_point\b[^\"']*\bSET\s+status\b", re.IGNORECASE
)


def _review_backend_files() -> list[tuple[Path, str]]:
    files: list[tuple[Path, str]] = []
    if REVIEW_MODULE_DIR.exists():
        for py in sorted(REVIEW_MODULE_DIR.rglob("*.py")):
            if is_exempt(py):
                continue
            files.append((py, _read_source(py)))
    for f in REVIEW_JOB_FILES:
        if f.exists() and not is_exempt(f):
            files.append((f, _read_source(f)))
    return files


def _review_files() -> list[tuple[Path, str]]:
    files = _review_backend_files()
    for f in REVIEW_FRONT_FILES:
        if f.exists() and not is_exempt(f):
            files.append((f, _read_source(f)))
    return files


def scan_reviews() -> list[str]:
    """复习域段（T-076）：每码断言齐备、clamp 有测有常量、逾期仍可完成、
    迁移单点白名单+目标字面量 ∈ §4 矩阵+矩阵边在位、逾期焦虑词 0 命中。"""
    hits: list[str] = []

    # 1) rev-error-codes-listed：AC-014 异常面每码断言（test_review.py 四码齐）
    if not REVIEW_TEST_FILE.exists():
        hits.append(f"rev-error-codes-listed: {_rel(REVIEW_TEST_FILE)}: 异常面测试文件缺失")
    else:
        t = _read_source(REVIEW_TEST_FILE)
        for code in REV_ERROR_CODES:
            if code not in t:
                hits.append(f"rev-error-codes-listed: {_rel(REVIEW_TEST_FILE)}: 缺断言 {code}")

    # 2) rev-clamp-tested：ai_adjust clamp [0.5,2.0]——常量在位（不可改值）+ 测试对照在位
    if not REVIEW_CONSTANTS_FILE.exists():
        hits.append(f"rev-clamp-tested: {_rel(REVIEW_CONSTANTS_FILE)}: 常量表缺失")
    else:
        c = _read_source(REVIEW_CONSTANTS_FILE)
        if not re.search(r"^AI_ADJUST_MIN\b[^#\n]*=\s*0\.5\b", c, re.MULTILINE):
            hits.append(f"rev-clamp-tested: {_rel(REVIEW_CONSTANTS_FILE)}: AI_ADJUST_MIN=0.5 缺失/被改")
        if not re.search(r"^AI_ADJUST_MAX\b[^#\n]*=\s*2\.0\b", c, re.MULTILINE):
            hits.append(f"rev-clamp-tested: {_rel(REVIEW_CONSTANTS_FILE)}: AI_ADJUST_MAX=2.0 缺失/被改")
    if REVIEW_TEST_FILE.exists():
        t = _read_source(REVIEW_TEST_FILE)
        if "AI_ADJUST_MIN" not in t or "AI_ADJUST_MAX" not in t:
            hits.append(f"rev-clamp-tested: {_rel(REVIEW_TEST_FILE)}: 缺 clamp 常量对照断言")

    # 3) rev-overdue-completable：逾期任务仍可 complete（AC-014-2 不惩罚性删除）
    if REVIEW_TEST_FILE.exists():
        t = _read_source(REVIEW_TEST_FILE)
        if "overdue" not in t or "complete" not in t:
            hits.append(f"rev-overdue-completable: {_rel(REVIEW_TEST_FILE)}: 缺逾期仍完成断言")

    # 4) rev-no-anxiety-words：逾期焦虑词域源 0 命中（注释/文档自述豁免）
    for f, text in _review_files():
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(REVIEW_SKIP_PREFIX):
                continue
            if REV_ANXIETY_RE.search(stripped):
                hits.append(f"rev-no-anxiety-words: {_rel(f)}:{i}: {stripped[:100]}")

    # 5) rev-migrate-matrix：迁移单点白名单 + 目标字面量白名单 + §4 矩阵边在位
    for f, text in _review_backend_files():
        calls = len(REV_LP_UPDATE_RE.findall(text))
        literals = REV_LP_LITERAL_RE.findall(text)
        for lit in sorted(set(literals)):
            if lit not in REVIEW_MIGRATE_WHITELIST:
                hits.append(
                    f"rev-migrate-matrix: {_rel(f)}: update_lp_status 目标「{lit}」不在 §4 矩阵白名单"
                )
        if calls != len(literals):
            hits.append(
                f"rev-migrate-matrix: {_rel(f)}: update_lp_status 存在非字面量目标调用（绕矩阵白名单）"
            )
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if REV_STATUS_UPDATE_RE.search(stripped):
                hits.append(f"rev-migrate-matrix: {_rel(f)}:{i}: 绕过 status_machine 直改 lp status")
    if not STATUS_MACHINE_FILE.exists():
        hits.append(f"rev-migrate-matrix: {_rel(STATUS_MACHINE_FILE)}: 状态机文件缺失")
    else:
        sm = _read_source(STATUS_MACHINE_FILE)
        for a, b in REVIEW_MATRIX_EDGES:
            if not re.search(rf"[\"']{a}[\"']\s*,\s*[\"']{b}[\"']", sm):
                hits.append(f"rev-migrate-matrix: {_rel(STATUS_MACHINE_FILE)}: §4 矩阵边 ({a},{b}) 缺失")
    return hits


def scan() -> list[str]:
    hits: list[str] = []
    for root in SCAN_DIRS:
        for glob in FILE_GLOBS:
            for file in root.rglob(glob):
                if is_exempt(file):
                    continue
                try:
                    text = file.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                for i, line in enumerate(text.splitlines(), start=1):
                    stripped = line.strip()
                    if stripped.startswith("#") or stripped.startswith("//"):
                        continue  # 注释/文档自述禁令不算实现
                    for rule, pattern in RULES:
                        if pattern.search(line):
                            rel = _rel(file)
                            hits.append(f"{rule}: {rel}:{i}: {stripped[:100]}")
    # 根目录启动脚本也在口径内（0.0.0.0 绑定红线）
    for bat in REPO_ROOT.glob("*.bat"):
        text = bat.read_text(encoding="utf-8", errors="ignore")
        for i, line in enumerate(text.splitlines(), start=1):
            if "0.0.0.0" in line and not line.strip().startswith(("rem", "#")):
                hits.append(f"wildcard-bind: {bat.name}:{i}: {line.strip()[:100]}")
    return hits


# --------------------------------------------------------------------------- #
# 监测域规则段（T-088）：08-monitoring-domain.md（constitution 一.4/一.7/一.9、二.5/二.7）
# AC-013 采集面自检：keydown/clipboard 内容字样 0 命中、meta 禁键只认 shared 白名单、
# status 只读常量表（R8 不可 settings/env）、分级逻辑唯一在 monitoring service
# （前端零阈值分支/零字面量阈值）、介入文案零赌博语汇、intervention 回执零 exp 写法。
# --------------------------------------------------------------------------- #
MON_BACKEND_DIRS = (
    REPO_ROOT / "backend" / "app" / "modules" / "monitoring",
    REPO_ROOT / "backend" / "app" / "modules" / "events",
)
MON_FRONT_SERVICE_FILES = (
    REPO_ROOT / "frontend" / "src" / "services" / "watchdog.ts",
    REPO_ROOT / "frontend" / "src" / "services" / "tracker.ts",
)
MON_FRONT_COMPONENT_DIR = REPO_ROOT / "frontend" / "src" / "components" / "monitoring"
MON_STATUS_FILE = REPO_ROOT / "backend" / "app" / "modules" / "monitoring" / "router.py"
MON_CONSTANTS_FILE = REPO_ROOT / "backend" / "app" / "config" / "constants.py"
MON_BACKEND_APP_DIR = REPO_ROOT / "backend" / "app"  # 5) 分级单点扫描根（测试可换 tmp 桩）
MON_KEYDOWN_RE = re.compile(
    r"(?i)keydown.*?\.(?:key|detail)\b|\.(?:key|detail)\b.*?keydown"
)
MON_CLIPBOARD_RE = re.compile(r"(?i)\bclipboard\b")
MON_META_BADKEY_RE = re.compile(
    r"[\"'](?:value|text|content|keystroke|input|password)[\"']\s*:", re.IGNORECASE
)
MON_ENV_FACE_RE = re.compile(r"os\.(?:getenv|environ)|load_dotenv|settings\.")
MON_THRESHOLD_RE = re.compile(r"\bIDLE_MS\b|\bSTRONG_MS\b|\bSWITCH_TAB_IMMEDIATE\b")
MON_FRONT_LITERAL_MS_RE = re.compile(r"\b(?:180[_ ]?000|300[_ ]?000|600[_ ]?000|1[_ ]800[_ ]?000)\b")
MON_KEYDOWN_SCOPE_FILES = REPO_ROOT / "frontend" / "src"
MON_GAMIFY_RE = re.compile(r"积分|金币|银币|经验值|排行榜|抽奖|扭蛋")
MON_EXP_FACE_RE = re.compile(
    r"\bapply_exp\b|\buser_skills\b|INSERT INTO (?:user_skills|achievement)|UPDATE (?:user_skills|achievement)",
)
MON_FRONT_EXP_CALL_RE = re.compile(r"/api/v1/(?:records|points|achievement|exp)\b")
# 分级常量唯一权威（阈值/冷却/文案组全部在此定义；改值走代码+台账路径）
MON_THRESHOLD_CONSTANTS = (
    "IDLE_MS",
    "STRONG_MS",
    "SWITCH_TAB_IMMEDIATE",
    "HINT_COOLDOWN_MS",
    "STRONG_COOLDOWN_MS",
    "STRONG_MAX_PER_DAY",
    "HINT_TEXTS",
    "STRONG_DEGRADE_REASON",
)


def _mon_backend_files() -> list[tuple[Path, str]]:
    files: list[tuple[Path, str]] = []
    for d in MON_BACKEND_DIRS:
        if not d.exists():
            continue
        for py in sorted(d.rglob("*.py")):
            if is_exempt(py):
                continue
            files.append((py, _read_source(py)))
    return files


def _mon_front_files() -> list[tuple[Path, str]]:
    files: list[tuple[Path, str]] = []
    for f in MON_FRONT_SERVICE_FILES:
        if f.exists() and not is_exempt(f):
            files.append((f, _read_source(f)))
    if MON_FRONT_COMPONENT_DIR.exists():
        for v in sorted(MON_FRONT_COMPONENT_DIR.rglob("*.vue")):
            if is_exempt(v):
                continue
            files.append((v, _read_source(v)))
    return files


def _mon_front_src_files() -> list[tuple[Path, str]]:
    """keydown/clipboard 采集红线扫描面：frontend/src 全部 ts/vue/js（测试豁免同口径）。"""
    files: list[tuple[Path, str]] = []
    for glob in ("*.ts", "*.vue", "*.js"):
        for f in MON_KEYDOWN_SCOPE_FILES.rglob(glob):
            if is_exempt(f):
                continue
            try:
                files.append((f, f.read_text(encoding="utf-8", errors="ignore")))
            except OSError:  # pragma: no cover
                continue
    return files


def scan_monitoring() -> list[str]:
    """监测域段（T-088）：采集红线（keydown 内容/clipboard/meta 禁键字段面）、
    /monitoring/status 只读常量表（无 settings/env 面）、分级逻辑唯一实现点
    （阈值常量只在 monitoring service 取用、前端无字面量阈值）、
    介入文案零赌博语汇、intervention 回执零 exp 写法、阈值常量表冻结在位。"""
    hits: list[str] = []

    backend_files = _mon_backend_files()
    front_files = _mon_front_files()

    # 1) mon-keydown-content-face：keydown 处理取 .key/.detail 内容字样（只准时间戳）
    # 2) mon-clipboard-face：clipboard 采集字样
    for f, text in _mon_front_src_files():
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(_SKIP_PREFIX):
                continue
            if MON_KEYDOWN_RE.search(stripped):
                hits.append(f"mon-keydown-content-face: {_rel(f)}:{i}: {stripped[:100]}")
            if MON_CLIPBOARD_RE.search(stripped):
                hits.append(f"mon-clipboard-face: {_rel(f)}:{i}: {stripped[:100]}")

    # 3) mon-meta-whitelist-single：meta 键权限唯一来自 shared/meta_whitelist.json；
    #    禁键字段面（value/text/content/keystroke/input/password 键字面量）双端 0 出现
    svc = _read_source(MON_BACKEND_DIRS[1] / "service.py") if MON_BACKEND_DIRS[1].exists() else ""
    if not MON_BACKEND_DIRS[1].exists():
        hits.append("mon-meta-whitelist-single: modules/events: 模块目录缺失")
    elif "meta_whitelist" not in svc:
        hits.append(
            "mon-meta-whitelist-single: modules/events/service.py: "
            "未引用 shared/meta_whitelist.json（meta 键白名单单源）"
        )
    for f, text in backend_files + front_files:
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(_SKIP_PREFIX):
                continue
            if re.search(r"^(?:FORBIDDEN|ALLOWED)[A-Z_]*\s*=|forbidden_keys\s*[:=]\s*\[", stripped):
                hits.append(f"mon-meta-whitelist-single: {_rel(f)}:{i}: {stripped[:100]}")
            elif MON_META_BADKEY_RE.search(stripped) and not re.search(r'["\']role["\']', stripped):
                # LLM 相邻的 {"role": ..., "content": ...} 是 prompt 消息体，非 behavior meta（豁免）
                hits.append(f"mon-meta-whitelist-single: {_rel(f)}:{i}: 禁键字面量键 {stripped[:80]}")

    # 4) mon-status-readonly-const：/monitoring/status 取常量表（R8 不可 settings/env/可配面）
    if not MON_STATUS_FILE.exists():
        hits.append(f"mon-status-readonly-const: {_rel(MON_STATUS_FILE)}: 端点文件缺失")
    else:
        router_src = _read_source(MON_STATUS_FILE)
        if "thresholds" not in router_src or "C.IDLE_MS" not in router_src:
            hits.append(
                f"mon-status-readonly-const: {_rel(MON_STATUS_FILE)}: "
                "阈值未逐值透传常量表（必须 thresholds{C.IDLE_MS,C.STRONG_MS}）"
            )
    for f, text in backend_files:
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(_SKIP_PREFIX):
                continue
            if MON_ENV_FACE_RE.search(stripped):
                hits.append(f"mon-status-readonly-const: {_rel(f)}:{i}: {stripped[:100]}")

    # 5) mon-grade-single-source：分级阈值唯一实现点在 monitoring module——
    #    backend 其他模块出现 IDLE_MS/STRONG_MS/SWITCH_TAB_IMMEDIATE 即越权判定；
    #    frontend 域文件无字面量阈值（只消费 status 响应 thresholds.idle_ms）
    for py in sorted(MON_BACKEND_APP_DIR.rglob("*.py")):
        if is_exempt(py):
            continue
        # 分级单点豁免区（相对 MON_BACKEND_APP_DIR 判定，tmp 桩与真仓同口径）：
        # 常量定义区 config/ 与唯一实现点 modules/monitoring/
        try:
            rel_inside = py.relative_to(MON_BACKEND_APP_DIR).as_posix()
        except ValueError:  # pragma: no cover
            rel_inside = str(py)
        if rel_inside.startswith("config/") or "modules/monitoring/" in rel_inside:
            continue
        for i, line in enumerate(_read_source(py).splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if MON_THRESHOLD_RE.search(stripped):
                hits.append(f"mon-grade-single-source: {_rel(py)}:{i}: {stripped[:100]}")
    for f, text in front_files:
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(_SKIP_PREFIX):
                continue
            if MON_FRONT_LITERAL_MS_RE.search(stripped):
                hits.append(f"mon-front-no-threshold-literal: {_rel(f)}:{i}: {stripped[:100]}")

    # 6) mon-no-gamify-copy：介入文案零赌博语汇（文案组唯一在后端常量表）
    for f, text in backend_files + front_files:
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(_SKIP_PREFIX):
                continue
            if MON_GAMIFY_RE.search(stripped):
                hits.append(f"mon-no-gamify-copy: {_rel(f)}:{i}: {stripped[:100]}")

    # 7) mon-receipt-no-exp：intervention 回执零经验/成就写法（exp 只有 exp_per_point/exp_per_keep 两源）
    for f, text in backend_files:
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(_SKIP_PREFIX):
                continue
            if MON_EXP_FACE_RE.search(stripped):
                hits.append(f"mon-receipt-no-exp: {_rel(f)}:{i}: {stripped[:100]}")
    for f, text in front_files:
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(_SKIP_PREFIX):
                continue
            if MON_FRONT_EXP_CALL_RE.search(stripped):
                hits.append(f"mon-receipt-no-exp: {_rel(f)}:{i}: {stripped[:100]}")

    # 8) mon-threshold-const-table：阈值/冷却/文案组常量表冻结在位
    if not MON_CONSTANTS_FILE.exists():
        hits.append(f"mon-threshold-const-table: {_rel(MON_CONSTANTS_FILE)}: 常量表文件缺失")
    else:
        consts = _read_source(MON_CONSTANTS_FILE)
        for name in MON_THRESHOLD_CONSTANTS:
            if not re.search(rf"^{name}\b", consts, re.MULTILINE):
                hits.append(f"mon-threshold-const-table: {_rel(MON_CONSTANTS_FILE)}: 常量缺失 {name}")
        for i, line in enumerate(consts.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#") or not stripped:
                continue
            if MON_ENV_FACE_RE.search(stripped):
                hits.append(f"mon-threshold-const-table: {_rel(MON_CONSTANTS_FILE)}:{i}: {stripped[:100]}")
    return hits



def _ding_files() -> list[tuple[Path, str]]:
    files: list[tuple[Path, str]] = []
    for root in DING_MODULES:
        if not root.exists():
            continue
        for py in sorted(root.rglob("*.py")):
            if is_exempt(py):
                continue
            files.append((py, py.read_text(encoding="utf-8", errors="ignore")))
    return files


def _py_callllm_missing_schema(text: str) -> int:
    """AST 检查：call_llm(...) 缺 `schema=` 关键字参数（决策点①②③ 强制）。

    豁免：`stream=True` 的流式散文调用（T-044 答疑）——无结构化输出语义，
    其同域判定调用（如范围 classify）仍必须带 schema。
    """
    bad = 0
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return 0  # 语法错误由其自身测试/自检出口兜住，不越权扫描
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", "")
            if name != "call_llm":
                continue
            if any(
                k.arg == "stream" and getattr(k.value, "value", None) is True
                for k in node.keywords
            ):
                continue
            if not any(k.arg == "schema" for k in node.keywords):
                bad += 1
    return bad


def scan_ding() -> list[str]:
    """定域规则段（T-030）：返回命中列表（rule: file:line: 片段）。"""
    hits: list[str] = []

    # ding-error-naming：错误码枚举/前端镜像文件中 ERROR_001 式成员命名
    enum_files = [
        REPO_ROOT / "backend" / "app" / "core" / "error_codes.py",
        REPO_ROOT / "frontend" / "src" / "services" / "errors.ts",
    ]
    for ef in enum_files:
        if not ef.exists():
            hits.append(f"ding-error-naming: {_rel(ef)}: 文件缺失")
            continue
        content = ef.read_text(encoding="utf-8", errors="ignore")
        for i, line in enumerate(content.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith(("#", "//")) or not stripped:
                continue
            if DING_ERROR_NAMING_RE.search(stripped):
                rel = _rel(ef)
                hits.append(f"ding-error-naming: {rel}:{i}: {stripped[:100]}")

    for file, text in _ding_files():
        rel = _rel(file)

        # ding-llm-no-schema：AST 面（决策点①②③ 必须带 schema=）
        if _py_callllm_missing_schema(text):
            hits.append(f"ding-llm-no-schema: {rel}: call_llm 缺 schema= 关键字（决策点强制结构化）")

        # ding-admin-in-business：定域业务代码禁 admin_*（仅测试入口）
        api_file = bool(DING_API_FILE_SUFFIX.search(file.name))
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(_SKIP_PREFIX):
                continue  # 注释/文档自述禁令不算实现
            if DING_ADMIN_RE.search(stripped):
                hits.append(f"ding-admin-in-business: {rel}:{i}: {stripped[:100]}")
            if api_file and DING_API_RE.search(stripped):
                hits.append(f"ding-api-userid-face: {rel}:{i}: {stripped[:100]}")
            if DING_DB_SECRET_RE.search(stripped):
                hits.append(f"ding-db-secret: {rel}:{i}: {stripped[:100]}")
    return hits


def main() -> int:
    hits = scan()
    ding_hits = scan_ding()
    kn_hits = scan_knowledge()
    lesson_hits = scan_lesson()
    check_hits = scan_check()
    rec_hits = scan_records()
    review_hits = scan_reviews()
    mon_hits = scan_monitoring()
    total = hits + ding_hits + kn_hits + lesson_hits + check_hits + rec_hits + review_hits + mon_hits
    if total:
        print(f"红线扫描命中 {len(total)} 处：")
        for h in total:
            print("  " + h)
        return 1
    print(
        "红线扫描 0 命中（wildcard-bind / hardcoded-secret / console-log-token"
        " + 定域段 ding-llm-no-schema / ding-admin / ding-api-userid / ding-db-secret / ding-error-naming"
        " + knowledge 段 kn-pdf-doublecheck / kn-uuid-upload / kn-user-path / kn-traversal-guard / kn-llm-wrap / kn-body-in-log"
        " + lesson 段 learn-side-effect-registry / learn-read-no-media-gen / learn-qa-outscope-write-guard"
        " / learn-content-no-anim / learn-chat-anim-allowlist / learn-secret-no-prompt"
        " + check 段 chk-judge-schema / chk-migrate-whitelist / chk-signals-triple"
        " / chk-no-gamification / chk-hint-cooldown-const"
        " + records 段 rec-no-gacha-monetize / rec-no-pvp-words / rec-exp-isolation-tested"
        " / rec-const-cannot-env"
        " + review 段 rev-error-codes-listed / rev-clamp-tested / rev-overdue-completable"
        " / rev-no-anxiety-words / rev-migrate-matrix"
        " + monitoring 段 mon-keydown-content-face / mon-clipboard-face / mon-meta-whitelist-single"
        " / mon-status-readonly-const / mon-grade-single-source / mon-front-no-threshold-literal"
        " / mon-no-gamify-copy / mon-receipt-no-exp / mon-threshold-const-table）"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
