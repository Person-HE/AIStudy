"""错误码注册表（T-006 规则 2）。

权威：error-handling.md §2 总表 1~50（D1 扩 45~50、D7 #20/#22 语义，均已重新签字）。
constitution 一.12：**新增码必须先补设计表**——本注册表逐字对照设计，代码内不许私加。
序号仅作连续性校验（L1：1~50 无缺号）；禁止 ERROR_001 式命名（铁律 5）。

http_status=None 的两码：#4 NETWORK_OFFLINE（前端本地码，不出网）、
#24 OUT_OF_KB_SCOPE（SSE event 通道，无 HTTP 语义）。
"""
from __future__ import annotations

from enum import Enum
from typing import Optional


class ErrorCode(Enum):
    """每码绑定 (序号, 默认 HTTP 状态, 用户中文提示)。message 为可直接 UI 展示的文案。"""

    VALIDATION_ERROR = (1, 422, "提示具体字段问题")
    RESOURCE_NOT_FOUND = (2, 404, "资源不存在或已删除")
    INTERNAL_ERROR = (3, 500, "出错了，请重试；已记录")
    NETWORK_OFFLINE = (4, None, "当前离线，AI 功能不可用，本地已学内容仍可查看")
    SETTING_KEY_LOCKED = (5, 400, "该参数不可修改")
    DIAGNOSIS_INPUT_INSUFFICIENT = (6, 400, "请先用大白话说说你想学什么")
    DIAGNOSIS_NOT_READY = (7, 409, "诊断还在进行中")
    DIAGNOSTIC_NOT_FOUND = (8, 404, "还没做过诊断")
    GOAL_NOT_FOUND = (9, 404, "目标不存在")
    DECOMPOSE_NOT_ATOMIC = (10, 500, "拆解未完成，正在重新生成")
    DECOMPOSE_FAILED = (11, 500, "计划生成失败，可点重试")
    KB_NAME_EXISTS = (12, 409, "知识库已存在")
    KB_NOT_FOUND = (13, 404, "知识库不存在或已删除")
    UNSUPPORTED_FILE_TYPE = (14, 415, "不支持该格式（仅 PDF/笔记/链接）")
    FILE_TOO_LARGE = (15, 413, "文件过大（≤20MB）")
    DOC_PARSE_FAILED = (16, 422, "资料解析失败，可重试或改传笔记")
    EXPAND_NO_POINT = (17, 500, "内容生成失败，可重试")
    VIDEO_GENERATION_FAILED = (18, 500, "视频生成失败，可重试")
    ANIMATION_GENERATION_FAILED = (19, 500, "动画生成失败，可重试")
    LESSON_NOT_GENERATED = (20, 404, "原文生成中，请稍候或重试")
    AI_UNAVAILABLE = (21, 503, "AI 暂不可用，本地已学内容仍可查看")
    AI_TIMEOUT = (22, 504, "AI 响应超时，请重试")
    AI_OUTPUT_INVALID = (23, 502, "AI 回复异常，已重试仍失败")
    OUT_OF_KB_SCOPE = (24, None, "超出当前知识库范围，可建议切换/新建知识库")
    CHECK_ALREADY_RUNNING = (25, 409, "有一次检验还没完成")
    CHECK_NOT_FOUND = (26, 404, "检验记录不存在")
    CHECK_ABORTED = (27, 409, "本次检验已中止，请重新开始")
    JUDGE_SIGNAL_MISSING = (28, 500, "判定数据异常，本次结果不生效")
    INVALID_STATE_TRANSITION = (29, 409, "当前状态不允许该操作")
    LP_NOT_FOUND = (30, 404, "学习点不存在")
    RECORD_PERIOD_INVALID = (31, 400, "查询参数不正确")
    REVIEW_TASK_NOT_FOUND = (32, 404, "复习任务不存在")
    REVIEW_TASK_ALREADY_DONE = (33, 409, "该复习已完成")
    EVENT_META_FORBIDDEN = (34, 400, "上报数据包含禁止采集内容")
    EVENT_TYPE_INVALID = (35, 400, "上报类型非法")
    EVENT_BATCH_TOO_LARGE = (36, 413, "上报批次过大（前端应分批）")
    PUSH_NOT_SUBSCRIBED = (37, 409, "尚未授权浏览器通知")
    PUSH_DELIVERY_FAILED = (38, 500, "推送失败，已降级站内通知")
    CONFIRM_REQUIRED = (39, 400, "请确认操作")
    RESTORE_WINDOW_EXPIRED = (40, 410, "已超过可恢复期限，无法撤销")
    EXPORT_FAILED = (41, 500, "导出失败，请重试")
    JOB_NOT_FOUND = (42, 404, "任务不存在")
    BACKUP_FAILED = (43, 500, "备份失败")
    TEXT_GENERATION_FAILED = (44, 500, "原文生成失败，可重试")
    GOAL_LIMIT = (45, 400, "目标数量已达上限，先完成或归档一些目标")
    KB_LIMIT = (46, 400, "知识库数量已达上限，先归档或删除部分")
    EXPAND_IN_PROGRESS = (47, 409, "该库正在生成内容，请稍后再试")
    QA_CONCURRENT = (48, 409, "该小点答疑进行中，请等待或刷新")
    CHECK_TURN_BUSY = (49, 409, "上一回合还没完成，请先作答")
    CHECK_NOT_RUNNING = (50, 409, "本次检验已结束，请重新开始")
    DOC_CONTENT_CONFLICT = (51, 409, "文档已在别处被修改，请刷新后重试")

    @property
    def seq(self) -> int:
        return self.value[0]

    @property
    def http_status(self) -> Optional[int]:
        return self.value[1]

    @property
    def message(self) -> str:
        return self.value[2]

    @classmethod
    def by_name(cls, name: str) -> "ErrorCode":
        """按码名查表；未知码 = 设计表外私加（constitution 一.12 防线）。"""
        try:
            return cls[name]
        except KeyError as exc:
            raise KeyError(
                f"错误码 {name!r} 不在 error-handling §2 总表（新增码必须先补设计表）"
            ) from exc


ALL_CODES: tuple[ErrorCode, ...] = tuple(sorted(ErrorCode, key=lambda c: c.seq))


def check_registry_continuous() -> None:
    """L1 连续性校验：1~51 无缺号、无重号。启动与单测各跑一次。

    #51 DOC_CONTENT_CONFLICT（2026-12-04 需求② · 文档编辑乐观锁）为第 51 号
    登记码（场景语义 + coverage 表已登记）；上限随登记推进。
    """
    seqs = [c.seq for c in ALL_CODES]
    if seqs != list(range(1, 52)):
        raise RuntimeError(f"错误码注册表与 §2 总表 1~51 不对应: {seqs}")


check_registry_continuous()
