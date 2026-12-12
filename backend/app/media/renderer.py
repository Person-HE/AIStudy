"""讲解媒体图形词汇表渲染器（PIL 逐帧 + ffmpeg 管道合成，零第三方 API）。

设计对齐《知识类型驱动的讲解内容设计方案》（_work/knowledge-lesson-design-proposal）：
- 分镜 schema 携带视觉语义（layout/elements/tone/action/at），本渲染器只负责忠实执行；
- 布局求解器：内容驱动构图（按元素数量与文本长度动态布点），不写死版式模板；
- 动画基元：enter（入场淡入上浮）/ grow（箭头生长）/ pulse（强调脉动）/
  strike（错误划除）/ swap（易混交换提示）；场景间用淡入淡出衔接；
- 动态第一性：每个元素有入场时刻与动作语义，静止大字报画面被 schema 禁止；
- 输出：1280×720 @24fps WebM（libvpx），帧经 rawvideo 管道喂 ffmpeg，不落中间文件。
"""
from __future__ import annotations

import math
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

from PIL import Image, ImageDraw, ImageFont

from app.media.schema import LessonScript, _Element, _Scene

# --------------------------------------------------------------------------- #
# 画布与调色（深色护眼底 + 六语义色——tone 与前端色语义一致）
# --------------------------------------------------------------------------- #
W, H, FPS = 1280, 720, 24
_BG = (15, 23, 42)        # slate-900 底
_PANEL = (30, 41, 59)     # slate-800 面板
_INK = (241, 245, 249)    # 主文字
_MUTED = (148, 163, 184)  # 副文字
_RULE = (51, 65, 85)      # 线
_TONES: dict[str, tuple[int, int, int]] = {
    "primary": (96, 165, 250),    # 蓝——主体/结构
    "accent": (251, 191, 36),     # 琥珀——强调/高亮信号
    "success": (52, 211, 153),    # 绿——正确/成功路径
    "danger": (248, 113, 113),    # 红——错误/警示
    "muted": (148, 163, 184),     # 灰——次要
}
_RENDER_TIMEOUT_S = 300
_VBITRATE = "1500k"
_ENTER_DUR = {"video": 0.45, "animation": 0.3}   # video 平缓 / animation 节奏更快
_FADE_S = 0.25                                    # 场景级淡入淡出时长


def _mix(c1: tuple[int, int, int], c2: tuple[int, int, int], f: float) -> tuple[int, int, int]:
    return tuple(int(round(a + (b - a) * f)) for a, b in zip(c1, c2))  # type: ignore[return-value]


def _tone_color(tone: str) -> tuple[int, int, int]:
    return _TONES.get(tone, _TONES["primary"])


@dataclass
class _Fonts:
    title: ImageFont.FreeTypeFont   # 场景标题 40
    head: ImageFont.FreeTypeFont    # 卡片主文 28
    body: ImageFont.FreeTypeFont    # 正文/口播 22
    small: ImageFont.FreeTypeFont   # 标注/表 18


def load_fonts(font_path: str | Path) -> _Fonts:
    """按字号加载同一字体家族（msyh.ttc 等，index 0）。
    字号体系取自 power-design 固定比例（title 44 / head 30 / body 24 / small 20，
    body≥24px 屏显底线；8pt 网格留白）。"""
    p = str(font_path)
    return _Fonts(
        title=ImageFont.truetype(p, 44),
        head=ImageFont.truetype(p, 30),
        body=ImageFont.truetype(p, 24),
        small=ImageFont.truetype(p, 20),
    )


_GLYPH_FALLBACK = str.maketrans({
    "₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4",
    "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9",
    "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4",
    "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9",
})


def _sanitize(text: str) -> str:
    """缺字形字符降级（部分中文字体无上下标数字字形，避免渲染成「豆腐块」）。"""
    return text.translate(_GLYPH_FALLBACK)


def _wrap(text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    """CJK 逐字断行（含标点悬挂简化：不重叠即收行）。"""
    text = _sanitize(text)
    lines: list[str] = []
    cur = ""
    for ch in text:
        if font.getlength(cur + ch) <= max_w or not cur:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines or [""]


def _ease(p: float) -> float:
    """smoothstep 缓动（起势/收势趋势）。"""
    p = max(0.0, min(1.0, p))
    return p * p * (3.0 - 2.0 * p)


def _el_anim(el: _Element, t: float, mode: str) -> dict[str, float] | None:
    """元素在场景内时刻 t 的动画状态：未入场→None；否则 alpha/offset/scale/grow/strike。"""
    if t < el.at:
        return None
    dur = _ENTER_DUR[mode]
    p = _ease((t - el.at) / dur)
    state: dict[str, float] = {"alpha": p, "dy": 24.0 * (1.0 - p), "scale": 1.0, "grow": 1.0, "strike": 0.0}
    if el.action == "grow":
        state["grow"] = _ease((t - el.at) / 0.6)
    if el.action == "pulse" and p >= 1.0:
        state["scale"] = 1.0 + 0.03 * (0.5 + 0.5 * math.sin(2.0 * math.pi * (t - el.at) / 1.4))
    if el.action in ("strike", "swap") and p >= 1.0:
        state["strike"] = _ease((t - el.at - dur) / 0.3)
    state["t"] = t
    return state


@dataclass
class _Placement:
    rect: tuple[int, int, int, int]  # x, y, w, h
    el: _Element
    slot: str = ""                   # 布局求解器附加语义（如 grid 行/表头、chain 首/尾）


# --------------------------------------------------------------------------- #
# 布局求解器：内容驱动构图（按元素数量/文本量动态布点，不写死模板）
# --------------------------------------------------------------------------- #
def _solve_layout(scene: _Scene) -> list[_Placement]:
    els = scene.elements
    n = len(els)
    if scene.layout == "focus":
        return _solve_focus(els)
    if scene.layout == "stack":
        out: list[_Placement] = []
        top, row_h, gap = 170, 108, 22
        for i, el in enumerate(els):
            out.append(_Placement((120, top + i * (row_h + gap), 1040, row_h), el))
        return out
    if scene.layout == "chain":
        out2: list[_Placement] = []
        per_row = 5
        rows = math.ceil(n / per_row) if n else 0
        for i, el in enumerate(els):
            row, col = divmod(i, per_row)
            if rows > 1:
                y = 200 + row * 220
                w, h = 200, 130
            else:
                y, w, h = 300, 220, 150
            if el.kind == "formula":
                w, h = 300, 170  # 公式元素加权放大（图解语汇：式子是主体）
            x = 90 + col * (236 if rows > 1 else 224)
            out2.append(_Placement((x, y, w, h), el))
        return out2
    if scene.layout == "pair":
        half = math.ceil(n / 2) if n else 0
        out3: list[_Placement] = []
        for i, el in enumerate(els):
            left = i < half
            col_x = 80 if left else 672
            j = i if left else i - half
            head_h = 84 if j == 0 else 118
            y = 170 + (0 if j == 0 else 104 + (j - 1) * 138)
            out3.append(_Placement((col_x, y, 528, head_h), el, slot="head" if j == 0 else "row"))
        return out3
    if scene.layout == "grid":
        return _solve_grid(els)
    if scene.layout == "timeline":
        out4: list[_Placement] = []
        span = 1040
        step = span / max(1, n - 1) if n > 1 else 0
        x0 = 120
        for i, el in enumerate(els):
            cx = int(x0 + (i * step if n > 1 else span / 2))
            out4.append(_Placement((cx - 140, 300, 280, 240), el))
        return out4
    return []  # 未知布局不画元素（schema 校验已拦截枚举外值）


def _solve_focus(els: list[_Element]) -> list[_Placement]:
    venn = [e for e in els if e.kind == "venn"]
    rest = [e for e in els if e.kind != "venn"]
    out: list[_Placement] = []
    if len(venn) == 1:
        out.append(_Placement((430, 150, 420, 380), venn[0], slot="venn"))
        badges = rest[:4]
        bw = 1180 // max(1, len(badges)) if badges else 0
        for i, el in enumerate(badges):
            out.append(_Placement((50 + i * bw, 556, bw - 16, 56), el, slot="badge"))
        return out
    if not rest:
        return []
    if len(rest) == 1:
        if rest[0].kind == "formula":
            return [_Placement((360, 210, 560, 280), rest[0])]
        return [_Placement((280, 230, 720, 260), rest[0])]
    cols = 2 if len(rest) <= 4 else 3
    gap, top = 24, 170
    cw = (1120 - gap * (cols - 1)) // cols
    rows = math.ceil(len(rest) / cols)
    ch = 200 if rows <= 2 else 150
    for i, el in enumerate(rest):
        r, c = divmod(i, cols)
        out.append(_Placement((80 + c * (cw + gap), top + r * (ch + gap), cw, ch), el))
    return out


def _solve_grid(els: list[_Element]) -> list[_Placement]:
    """表格布局：首元素为表头（sub 用「｜」分隔对象名），其余为行（label=维度名，sub=各对象取值）。"""
    if not els:
        return []
    out: list[_Placement] = []
    header = els[0]
    out.append(_Placement((80, 170, 1120, 72), header, slot="thead"))
    rows = els[1:7]
    row_h, gap = 74, 14
    for i, el in enumerate(rows):
        y = 258 + i * (row_h + gap)
        if y + row_h > 560:
            break
        out.append(_Placement((80, y, 1120, row_h), el, slot="trow"))
    return out


# --------------------------------------------------------------------------- #
# 元素绘制基元（RGBA 覆盖层 → alpha_composite，支持逐元素透明度）
# --------------------------------------------------------------------------- #
def _overlay() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def _blend(base: Image.Image, over: Image.Image) -> Image.Image:
    return Image.alpha_composite(base, over)


def _draw_panel(
    ov: ImageDraw.ImageDraw,
    rect: tuple[int, int, int, int],
    tone: tuple[int, int, int],
    alpha: int,
    *,
    fill: bool = True,
    radius: int = 16,
    border_w: int = 2,
) -> None:
    x, y, w, h = rect
    if fill:
        ov.rounded_rectangle((x, y, x + w, y + h), radius=radius, fill=(*_PANEL, alpha))
    ov.rounded_rectangle(
        (x, y, x + w, y + h), radius=radius,
        outline=(*tone, min(255, alpha + 40)), width=border_w,
    )


def _put_text(
    ov: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    color: tuple[int, int, int],
    alpha: int,
    anchor: str = "la",
) -> None:
    ov.text(xy, text, font=font, fill=(*color, alpha), anchor=anchor)


def _center_text(
    ov: ImageDraw.ImageDraw,
    rect: tuple[int, int, int, int],
    lines: list[str],
    font: ImageFont.FreeTypeFont,
    color: tuple[int, int, int],
    alpha: int,
    line_gap: int = 6,
) -> int:
    """在 rect 内垂直居中画多行文本，返回实际行高合计。"""
    x, y, w, h = rect
    lh = font.size + line_gap
    total = lh * len(lines)
    ty = y + max(0, (h - total) // 2)
    for ln in lines:
        _put_text(ov, (x + w // 2, ty), ln, font, color, alpha, anchor="ma")
        ty += lh
    return total


def _draw_card(base: Image.Image, pc: _Placement, st: dict[str, float], fonts: _Fonts) -> Image.Image:
    img, ov = _overlay()
    a = int(255 * st["alpha"])
    x, y, w, h = pc.rect
    y2 = int(y + st["dy"])
    tone = _tone_color(pc.el.tone)
    scale = st["scale"]
    if scale != 1.0:
        cx, cy = x + w / 2, y2 + h / 2
        w2, h2 = int(w * scale), int(h * scale)
        rect = (int(cx - w2 / 2), int(cy - h2 / 2), w2, h2)
    else:
        rect = (x, y2, w, h)
    _draw_panel(ov, rect, tone, a)
    label_lines = _wrap(pc.el.label, fonts.head, rect[2] - 36)[:3]
    sub_lines = _wrap(pc.el.sub, fonts.small, rect[2] - 36)[:2] if pc.el.sub else []
    _center_text(ov, (rect[0], rect[1] + (0 if not sub_lines else 10), rect[2], rect[3] - (26 if sub_lines else 0)),
                 label_lines, fonts.head, _INK, a)
    if sub_lines:
        _put_text(ov, (rect[0] + rect[2] // 2, rect[1] + rect[3] - 6 - len(sub_lines) * 24),
                  "\n".join(sub_lines), fonts.small, _MUTED, a, anchor="ma")
    if st["strike"] > 0 and pc.el.action == "strike":
        sx = rect[0] + 14
        ex = rect[0] + 14 + int((rect[2] - 28) * st["strike"])
        cy = rect[1] + rect[3] // 2
        ov.line((sx, cy, ex, cy), fill=(*_TONES["danger"], a), width=5)
    if pc.el.action == "swap" and st["alpha"] >= 1.0:
        _put_text(ov, (rect[0] + 16, rect[1] + rect[3] // 2), "⇄", fonts.head,
                  _TONES["accent"], a, anchor="lm")
    return _blend(base, img)


def _draw_node(base: Image.Image, pc: _Placement, st: dict[str, float], fonts: _Fonts) -> Image.Image:
    img, ov = _overlay()
    a = int(255 * st["alpha"])
    x, y, w, h = pc.rect
    tone = _tone_color(pc.el.tone)
    y2 = int(y + st["dy"])
    ch = 78
    pill = (x + (w - w) // 2, y2 + (h - ch) // 2 if pc.slot == "" else y2, w, ch)
    ov.rounded_rectangle((pill[0], pill[1], pill[0] + pill[2], pill[1] + pill[3]),
                         radius=ch // 2, fill=(*_mix(_PANEL, tone, 0.22), a),
                         outline=(*tone, min(255, a + 40)), width=2)
    lines = _wrap(pc.el.label, fonts.head, pill[2] - 32)[:2]
    _center_text(ov, (pill[0], pill[1] + (0 if pc.el.sub else 4), pill[2],
                      pill[3] - (26 if pc.el.sub else 0)), lines, fonts.head, _INK, a)
    if pc.el.sub:
        _put_text(ov, (pill[0] + pill[2] // 2, pill[1] + pill[3] + 6), pc.el.sub,
                  fonts.small, _MUTED, a, anchor="ma")
    return _blend(base, img)


def _draw_arrow(base: Image.Image, pc: _Placement, st: dict[str, float], fonts: _Fonts) -> Image.Image:
    img, ov = _overlay()
    a = int(255 * st["alpha"])
    x, y, w, h = pc.rect
    tone = _tone_color(pc.el.tone if pc.el.tone != "primary" else "muted")
    y2 = y + int(st["dy"]) + h // 2
    length = int(w * st["grow"])
    x0, x1 = x, x + max(0, length - 14)
    ov.line((x0, y2, x1, y2), fill=(*tone, a), width=4)
    if st["grow"] > 0.55:  # 箭头头部随生长后段出现
        ah = int(12 * (st["grow"] - 0.55) / 0.45)
        ov.polygon([(x + max(0, length - 14), y2 - ah), (x + max(0, length - 14), y2 + ah),
                    (x + length, y2)], fill=(*tone, a))
    if pc.el.label:
        _put_text(ov, (x + w // 2, y2 - 34), pc.el.label, fonts.small, _MUTED, a, anchor="ma")
    return _blend(base, img)


def _draw_listrow(base: Image.Image, pc: _Placement, st: dict[str, float], fonts: _Fonts) -> Image.Image:
    img, ov = _overlay()
    a = int(255 * st["alpha"])
    x, y, w, h = pc.rect
    y2 = int(y + st["dy"])
    tone = _tone_color(pc.el.tone)
    cx, cy = x + 34, y2 + h // 2
    ov.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), fill=(*tone, a))
    lines = _wrap(pc.el.label, fonts.head, w - 500)[:1]
    _put_text(ov, (cx + 24, cy), lines[0], fonts.head, _INK, a, anchor="lm")
    if pc.el.sub:
        # 自适应：sub 紧随 label 实际宽度排布（相关≤24px），剩余宽度不足则换行下坠
        label_w = fonts.head.getlength(lines[0])
        sub_x = cx + 24 + int(label_w) + 24
        remain = x + w - 24 - sub_x
        if remain >= 260:
            sub_lines = _wrap(pc.el.sub, fonts.body, remain)[:2]
            ty = cy - (len(sub_lines) * 26) // 2
            for ln in sub_lines:
                _put_text(ov, (sub_x, ty + 13), ln, fonts.body, _MUTED, a, anchor="lm")
                ty += 26
        else:
            sub_lines = _wrap(pc.el.sub, fonts.body, w - 80)[:2]
            ty = cy + 24
            for ln in sub_lines:
                _put_text(ov, (cx + 24, ty + 13), ln, fonts.body, _MUTED, a, anchor="lm")
                ty += 26
    if st["strike"] > 0 and pc.el.action == "strike":
        ov.line((x + 12, cy, x + 12 + int((w - 24) * st["strike"]), cy),
                fill=(*_TONES["danger"], a), width=5)
    return _blend(base, img)


def _draw_grid_row(base: Image.Image, pc: _Placement, st: dict[str, float], fonts: _Fonts) -> Image.Image:
    img, ov = _overlay()
    a = int(255 * st["alpha"])
    x, y, w, h = pc.rect
    y2 = int(y + st["dy"])
    is_head = pc.slot == "thead"
    tone = _tone_color(pc.el.tone)
    if is_head:
        ov.rounded_rectangle((x, y2, x + w, y2 + h), radius=10, fill=(*_mix(_PANEL, tone, 0.30), a))
    else:
        ov.rounded_rectangle((x, y2, x + w, y2 + h), radius=10, fill=(*_PANEL, int(a * 0.85)))
    dim_font = fonts.head if is_head else fonts.body
    _put_text(ov, (x + 20, y2 + h // 2), pc.el.label, dim_font, _INK, a, anchor="lm")
    cells = (pc.el.sub or "").split("｜") if pc.el.sub else []
    cw = (w - 240) // max(1, len(cells)) if cells else 0
    for i, cell in enumerate(cells):
        lines = _wrap(cell, fonts.small if not is_head else fonts.body, cw - 16)[:2]
        _center_text(ov, (x + 240 + i * cw, y2, cw, h), lines,
                     fonts.body if is_head else fonts.small, _INK if is_head else _MUTED, a)
    if not is_head and st["strike"] > 0:
        ov.line((x + 8, y2 + h // 2, x + 8 + int((w - 16) * st["strike"]), y2 + h // 2),
                fill=(*_TONES["danger"], a), width=4)
    return _blend(base, img)


def _draw_venn(base: Image.Image, pc: _Placement, st: dict[str, float], fonts: _Fonts) -> Image.Image:
    img, ov = _overlay()
    a = int(255 * st["alpha"])
    x, y, w, h = pc.rect
    r = min(h // 2 - 24, 150)
    cy = y + h // 2
    c1 = (x + w // 2 - r // 2, cy)
    c2 = (x + w // 2 + r // 2, cy)
    t1 = _TONES["primary"]
    t2 = _TONES["accent"]
    ov.ellipse((c1[0] - r, cy - r, c1[0] + r, cy + r), fill=(*t1, int(a * 0.25)),
               outline=(*t1, a), width=3)
    ov.ellipse((c2[0] - r, cy - r, c2[0] + r, cy + r), fill=(*t2, int(a * 0.25)),
               outline=(*t2, a), width=3)
    lines1 = _wrap(pc.el.label, fonts.head, r)[:2]
    _center_text(ov, (c1[0] - r // 2 - 20, cy - 20, r + 40, 40), lines1, fonts.head, _INK, a)
    if pc.el.sub:
        lines2 = _wrap(pc.el.sub, fonts.head, r)[:2]
        _center_text(ov, (c2[0] - r // 2 - 20, cy - 20, r + 40, 40), lines2, fonts.head, _INK, a)
    return _blend(base, img)


def _draw_timeline(base: Image.Image, pc: _Placement, st: dict[str, float], fonts: _Fonts) -> Image.Image:
    img, ov = _overlay()
    a = int(255 * st["alpha"])
    x, y, w, h = pc.rect
    cx = x + w // 2
    cy = y + h // 2 - 30
    tone = _tone_color(pc.el.tone)
    ov.ellipse((cx - 10, cy - 10, cx + 10, cy + 10), fill=(*tone, a),
               outline=(*_INK, a), width=2)
    if pc.el.sub:
        sub_lines = _wrap(pc.el.sub, fonts.small, w - 12)[:2]
        ty = cy - 34 - len(sub_lines) * 22
        for ln in sub_lines:
            _put_text(ov, (cx, ty), ln, fonts.small, _MUTED, a, anchor="ma")
            ty += 22
    label_lines = _wrap(pc.el.label, fonts.body, w - 12)[:3]
    ty2 = cy + 26
    for ln in label_lines:
        _put_text(ov, (cx, ty2), ln, fonts.body, _INK, a, anchor="ma")
        ty2 += 26
    return _blend(base, img)


def _draw_formula(base: Image.Image, pc: _Placement, st: dict[str, float], fonts: _Fonts) -> Image.Image:
    img, ov = _overlay()
    a = int(255 * st["alpha"])
    x, y, w, h = pc.rect
    y2 = int(y + st["dy"])
    tone = _tone_color(pc.el.tone)
    _draw_panel(ov, (x, y2, w, h), tone, a, radius=12)
    ov.rounded_rectangle((x, y2, x + 6, y2 + h), radius=3, fill=(*tone, a))
    lines = _wrap(pc.el.label, fonts.title, w - 60)[:2]
    _center_text(ov, (x, y2 + (0 if pc.el.sub else 10), w, h - (30 if pc.el.sub else 0)),
                 lines, fonts.title, _INK, a)
    if pc.el.sub:
        _put_text(ov, (x + w // 2, y2 + h - 10), pc.el.sub, fonts.small, _MUTED, a, anchor="ms")
    return _blend(base, img)


def _draw_badge(base: Image.Image, pc: _Placement, st: dict[str, float], fonts: _Fonts) -> Image.Image:
    img, ov = _overlay()
    a = int(255 * st["alpha"])
    x, y, w, h = pc.rect
    y2 = int(y + st["dy"])
    tone = _tone_color(pc.el.tone)
    # 内容自适应小铭牌（不撑满槽位）：宽度=min(槽宽, 内容+48)，高度固定 52，槽内居中
    lines = _wrap(pc.el.label, fonts.small, w - 40)[:1]
    tw = min(w - 8, int(fonts.small.getlength(lines[0])) + 48)
    bh = 52
    bx = x + max(0, (w - tw) // 2)
    by = y2 + max(0, (h - bh) // 2 if not pc.el.sub else (h - bh - 20) // 2)
    ov.rounded_rectangle((bx, by, bx + tw, by + bh), radius=bh // 2,
                         fill=(*_mix(_PANEL, tone, 0.20), a), outline=(*tone, min(255, a + 40)), width=2)
    _put_text(ov, (bx + tw // 2, by + bh // 2), lines[0], fonts.small, _INK, a, anchor="mm")
    if pc.el.sub:
        _put_text(ov, (bx + tw // 2, by + bh + 4), pc.el.sub, fonts.small, _MUTED, a, anchor="ma")
    if st["strike"] > 0:
        ov.line((bx + 10, by + bh // 2, bx + 10 + int((tw - 20) * st["strike"]), by + bh // 2),
                fill=(*_TONES["danger"], a), width=4)
    return _blend(base, img)


def _draw_cells(base: Image.Image, pc: _Placement, st: dict[str, float], fonts: _Fonts) -> Image.Image:
    """格子序列（图解库语汇：数组/串/窗口=一排格子，主文字居中+下标小字）。
    label 用「｜」分隔格子内容；sub 用「｜」分隔各格下标（可空段跳过）。
    逐格错峰入场（每格 +0.15s），tone 即格子状态色。"""
    img, ov = _overlay()
    a = int(255 * st["alpha"])
    x, y, w, h = pc.rect
    y2 = int(y + st["dy"])
    tone = _tone_color(pc.el.tone)
    items = [c for c in (pc.el.label or "").split("｜") if c]
    idxs = [c for c in (pc.el.sub or "").split("｜")] if pc.el.sub else []
    n = max(1, len(items))
    cell_w = min(72, (w - 8 * (n - 1)) // n)
    cell_h = min(64, h - 34)
    total_w = n * cell_w + 8 * (n - 1)
    x0 = x + max(0, (w - total_w) // 2)
    for i, item in enumerate(items):
        ca = int(a * _ease((st["t"] - pc.el.at - i * 0.15) / 0.3)) if st["t"] >= pc.el.at + i * 0.15 else 0
        if ca <= 0:
            continue
        cx = x0 + i * (cell_w + 8)
        ov.rounded_rectangle((cx, y2, cx + cell_w, y2 + cell_h), radius=6,
                             fill=(*_mix(_BG, tone, 0.14), ca),
                             outline=(*tone, min(255, ca + 30)), width=2)
        lines = _wrap(item, fonts.head, cell_w - 12)[:1]
        _put_text(ov, (cx + cell_w // 2, y2 + cell_h // 2), lines[0], fonts.head, _INK, ca, anchor="mm")
        if i < len(idxs) and idxs[i]:
            _put_text(ov, (cx + cell_w // 2, y2 + cell_h + 6), idxs[i], fonts.small, _MUTED, ca, anchor="ma")
    return _blend(base, img)


def _draw_pointer(base: Image.Image, pc: _Placement, st: dict[str, float], fonts: _Fonts) -> Image.Image:
    """指针（图解库语汇：竖直指示箭头 + 名牌，指向其 slot 区域的对象）。"""
    img, ov = _overlay()
    a = int(255 * st["alpha"])
    x, y, w, h = pc.rect
    tone = _tone_color(pc.el.tone)
    cx = x + w // 2
    drop = int(46 * st["grow"]) if pc.el.action == "grow" else 0
    ay = y2 = int(y + st["dy"])
    ov.line((cx, ay, cx, ay + 34 + drop), fill=(*tone, a), width=4)
    ov.polygon([(cx - 9, ay + 34 + drop), (cx + 9, ay + 34 + drop), (cx, ay + 52 + drop)],
               fill=(*tone, a))
    if pc.el.label:
        lines = _wrap(pc.el.label, fonts.small, w)[:1]
        _put_text(ov, (cx, ay + 56 + drop), lines[0], fonts.small, tone, a, anchor="ma")
    return _blend(base, img)


_DRAWERS = {
    "card": _draw_card,
    "node": _draw_node,
    "arrow": _draw_arrow,
    "list": _draw_listrow,
    "table": _draw_grid_row,
    "venn": _draw_venn,
    "timeline": _draw_timeline,
    "formula": _draw_formula,
    "badge": _draw_badge,
    "cells": _draw_cells,
    "pointer": _draw_pointer,
}


# --------------------------------------------------------------------------- #
# 场景帧合成
# --------------------------------------------------------------------------- #
def _scene_base(scene: _Scene, t: float, fonts: _Fonts, alpha_scale: float = 1.0,
                total_scenes: int = 0) -> Image.Image:
    """底图：背景 + 场景标题 + 口播字幕带 + 侧栏提示。alpha_scale 用于场景级淡入淡出。"""
    img = Image.new("RGBA", (W, H), (*_BG, 255))
    ov = ImageDraw.Draw(img)
    a = int(255 * alpha_scale)
    # 场景标题（左上）+ 强调下划杠（信号原则）
    _put_text(ov, (64, 44), scene.title, fonts.title, _INK, a)
    ov.rounded_rectangle((64, 104, 64 + 76, 109), radius=2, fill=(*_TONES["accent"], a))
    # 进度指示（图解库 top-bar 语汇：k/N + hairline 进度条，降低观看者迷路感）
    if total_scenes:
        k = min(scene.idx, total_scenes)
        _put_text(ov, (W - 64, 44), f"{k:02d}/{total_scenes:02d}", fonts.body, _MUTED, a, anchor="rm")
        bar_w = 220
        bx0, by = W - 64 - bar_w, 78
        ov.rounded_rectangle((bx0, by, bx0 + bar_w, by + 4), radius=2, fill=(*_RULE, a))
        fill_w = int(bar_w * k / total_scenes)
        if fill_w > 0:
            ov.rounded_rectangle((bx0, by, bx0 + fill_w, by + 4), radius=2, fill=(*_TONES["primary"], a))
    # 口播字幕带（底部，≤2 行——冗余原则：画面元素为短标签，长解释归字幕）
    sub_lines = _wrap(scene.narr, fonts.body, 1080)[:2]
    band_y = H - 96
    ov.rectangle((0, band_y - 6, W, H), fill=(*_mix(_BG, _PANEL, 0.55), a))
    ty = band_y + (66 - len(sub_lines) * 28) // 2
    for ln in sub_lines:
        _put_text(ov, (W // 2, ty), ln, fonts.body, _MUTED, a, anchor="ma")
        ty += 28
    # 侧栏提示（note 右上角小牌——如「这一步为什么合法」）
    if scene.note:
        note_lines = _wrap(scene.note, fonts.small, 300)[:2]
        nw = int(max(fonts.small.getlength(ln) for ln in note_lines)) + 36
        nh = 30 * len(note_lines) + 18
        nx, ny = W - 64 - nw, 120
        ov.rounded_rectangle((nx, ny, nx + nw, ny + nh), radius=10,
                             fill=(*_mix(_PANEL, _TONES["accent"], 0.16), a),
                             outline=(*_TONES["accent"], a), width=2)
        ny2 = ny + 9
        for ln in note_lines:
            _put_text(ov, (nx + nw // 2, ny2), ln, fonts.small, _INK, a, anchor="ma")
            ny2 += 30
    return img


def scene_frame(scene: _Scene, t: float, fonts: _Fonts, mode: str, total_scenes: int = 0) -> Image.Image:
    """场景内时刻 t 的一帧（RGBA）。元素按 at 逐个入场并执行动作语义。"""
    fade = min(1.0, t / _FADE_S, max(0.0, (scene.seconds - t) / _FADE_S))
    frame = _scene_base(scene, t, fonts, alpha_scale=fade, total_scenes=total_scenes)
    for pc in _solve_layout(scene):
        drawer = _DRAWERS.get(pc.el.kind)
        if drawer is None:
            continue
        st = _el_anim(pc.el, t, mode)
        if st is None:
            continue
        if st["alpha"] <= 0:
            continue
        st = dict(st)
        st["alpha"] *= fade
        frame = drawer(frame, pc, st, fonts)
    return frame


def iter_script_frames(script: LessonScript, fonts: _Fonts, mode: str) -> Iterator[Image.Image]:
    """整片帧迭代器：逐场景按时长产帧（元素入场/动作/场景淡入淡出全在此发生）。"""
    for sc in script.scenes:
        n = max(1, round(sc.seconds * FPS))
        for i in range(n):
            yield scene_frame(sc, i / FPS, fonts, mode, total_scenes=len(script.scenes))


# --------------------------------------------------------------------------- #
# ffmpeg 管道合成（rawvideo → libvpx WebM，零中间文件）
# --------------------------------------------------------------------------- #
def render_script(
    script: LessonScript,
    out_path: Path,
    *,
    mode: str,
    font: Path,
    ffmpeg: str,
) -> None:
    """同步渲染整片脚本 → WebM。cwd 不变（管道无相对路径转义问题）。"""
    fonts = load_fonts(font)
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-c:v", "libvpx", "-b:v", _VBITRATE, "-g", str(FPS * 4), "-r", str(FPS),
        str(out_path),
    ]
    proc = subprocess.Popen(  # noqa: S603 — 参数全内置模板，无用户可控 shell
        cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    try:
        assert proc.stdin is not None
        for frame in iter_script_frames(script, fonts, mode):
            proc.stdin.write(frame.convert("RGB").tobytes())
        proc.stdin.close()
    finally:
        try:
            proc.wait(timeout=_RENDER_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise RuntimeError("ffmpeg 渲染超时") from None
    if proc.returncode != 0 or not out_path.is_file() or out_path.stat().st_size == 0:
        err = (proc.stderr.read() if proc.stderr else b"")[-800:]
        raise RuntimeError(f"ffmpeg 渲染失败: {err.decode(errors='replace')}")


__all__ = [
    "W", "H", "FPS",
    "load_fonts",
    "scene_frame",
    "iter_script_frames",
    "render_script",
    "_solve_layout",
]
