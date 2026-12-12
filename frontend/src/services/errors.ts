// 错误码镜像表（T-006 规则 5）—— 与后端 core/error_codes.py、设计 error-handling.md §2 同源。
// NETWORK_OFFLINE 为前端本地码（navigator.onLine=false，AC-001-2），不出网。
// 新增/修改码必须先改设计表，再同步此表与后端注册表。

export interface ApiErrorBody {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}

export const ERROR_CODES: Record<string, string> = {
  VALIDATION_ERROR: "提示具体字段问题",
  RESOURCE_NOT_FOUND: "资源不存在或已删除",
  INTERNAL_ERROR: "出错了，请重试；已记录",
  NETWORK_OFFLINE: "当前离线，AI 功能不可用，本地已学内容仍可查看",
  SETTING_KEY_LOCKED: "该参数不可修改",
  DIAGNOSIS_INPUT_INSUFFICIENT: "请先用大白话说说你想学什么",
  DIAGNOSIS_NOT_READY: "诊断还在进行中",
  DIAGNOSTIC_NOT_FOUND: "还没做过诊断",
  GOAL_NOT_FOUND: "目标不存在",
  DECOMPOSE_NOT_ATOMIC: "拆解未完成，正在重新生成",
  DECOMPOSE_FAILED: "计划生成失败，可点重试",
  KB_NAME_EXISTS: "知识库已存在",
  KB_NOT_FOUND: "知识库不存在或已删除",
  UNSUPPORTED_FILE_TYPE: "不支持该格式（仅 PDF/笔记/链接）",
  FILE_TOO_LARGE: "文件过大（≤20MB）",
  DOC_PARSE_FAILED: "资料解析失败，可重试或改传笔记",
  EXPAND_NO_POINT: "内容生成失败，可重试",
  VIDEO_GENERATION_FAILED: "视频生成失败，可重试",
  ANIMATION_GENERATION_FAILED: "动画生成失败，可重试",
  LESSON_NOT_GENERATED: "原文生成中，请稍候或重试",
  AI_UNAVAILABLE: "AI 暂不可用，本地已学内容仍可查看",
  AI_TIMEOUT: "AI 响应超时，请重试",
  AI_OUTPUT_INVALID: "AI 回复异常，已重试仍失败",
  OUT_OF_KB_SCOPE: "超出当前知识库范围，可建议切换/新建知识库",
  CHECK_ALREADY_RUNNING: "有一次检验还没完成",
  CHECK_NOT_FOUND: "检验记录不存在",
  CHECK_ABORTED: "本次检验已中止，请重新开始",
  JUDGE_SIGNAL_MISSING: "判定数据异常，本次结果不生效",
  INVALID_STATE_TRANSITION: "当前状态不允许该操作",
  LP_NOT_FOUND: "学习点不存在",
  RECORD_PERIOD_INVALID: "查询参数不正确",
  REVIEW_TASK_NOT_FOUND: "复习任务不存在",
  REVIEW_TASK_ALREADY_DONE: "该复习已完成",
  EVENT_META_FORBIDDEN: "上报数据包含禁止采集内容",
  EVENT_TYPE_INVALID: "上报类型非法",
  EVENT_BATCH_TOO_LARGE: "上报批次过大（前端应分批）",
  PUSH_NOT_SUBSCRIBED: "尚未授权浏览器通知",
  PUSH_DELIVERY_FAILED: "推送失败，已降级站内通知",
  CONFIRM_REQUIRED: "请确认操作",
  RESTORE_WINDOW_EXPIRED: "已超过可恢复期限，无法撤销",
  EXPORT_FAILED: "导出失败，请重试",
  JOB_NOT_FOUND: "任务不存在",
  BACKUP_FAILED: "备份失败",
  TEXT_GENERATION_FAILED: "原文生成失败，可重试",
  GOAL_LIMIT: "目标数量已达上限，先完成或归档一些目标",
  KB_LIMIT: "知识库数量已达上限，先归档或删除部分",
  EXPAND_IN_PROGRESS: "该库正在生成内容，请稍后再试",
  QA_CONCURRENT: "该小点答疑进行中，请等待或刷新",
  CHECK_TURN_BUSY: "上一回合还没完成，请先作答",
  CHECK_NOT_RUNNING: "本次检验已结束，请重新开始",
  DOC_CONTENT_CONFLICT: "文档已在别处被修改，请刷新后重试",
};

export class ApiError extends Error {
  code: string;
  details: Record<string, unknown>;

  constructor(body: ApiErrorBody) {
    super(body.message);
    this.code = body.code;
    this.details = body.details ?? {};
  }

  static offline(): ApiError {
    return new ApiError({ code: "NETWORK_OFFLINE", message: ERROR_CODES.NETWORK_OFFLINE });
  }
}

export function isKnownCode(code: string): boolean {
  return code in ERROR_CODES;
}
