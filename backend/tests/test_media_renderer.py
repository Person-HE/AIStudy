"""媒体渲染器与 schema 单测（知识类型驱动改造配套）。

覆盖：
- schema 校验：payload 与 knowledge_type 必须匹配；场景 at≤seconds；idx 连续；总时长预算。
- 布局求解器：内容驱动构图（chain 两行折行 / grid 表格行数 / focus 单主体 / venn 特例）。
- 逐帧合成：scene_frame 产出 1280×720 非空帧，元素入场后画面出现非背景像素。
- 真 ffmpeg 烟测：render_script 产出 WebM（缺 ffmpeg/字体则 skip——与 T-042 口径一致）。
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.media.renderer import FPS, H, W, _solve_layout, iter_script_frames, load_fonts, render_script, scene_frame
from app.media.schema import LessonContent, LessonScript, _ConceptPayload, _Element, _FactPayload, _Point, _Scene


def _fact_point() -> dict:
    return {
        "heading": "叶绿体",
        "knowledge_type": "fact",
        "body": "光合作用的场所是叶绿体。",
        "payload": {"definition": "绿色植物进行光合作用的细胞器", "origin": "因呈绿色得名"},
    }


def test_payload_type_must_match_knowledge_type():
    with pytest.raises(ValidationError):
        LessonContent.model_validate({
            "title": "t", "overview": "o", "summary": "s",
            "points": [{**_fact_point(), "payload": _ConceptPayload(
                definition="d", features=["f"], positives=["p"], negatives=["n"],
            ).model_dump()}],
        })
    ok = LessonContent.model_validate({"title": "t", "overview": "o", "summary": "s", "points": [_fact_point()]})
    assert isinstance(ok.points[0].payload, _FactPayload)


def test_scene_constraints():
    el = {"kind": "card", "label": "x", "tone": "primary", "action": "enter", "at": 9.0}
    with pytest.raises(ValidationError):  # at 超出场景时长
        _Scene.model_validate({"idx": 1, "layout": "focus", "title": "t", "narr": "n",
                              "seconds": 5.0, "elements": [el]})
    with pytest.raises(ValidationError):  # idx 不连续
        LessonScript.model_validate({"scenes": [
            {"idx": 2, "layout": "focus", "title": "t", "narr": "n", "seconds": 3.0},
            {"idx": 1, "layout": "focus", "title": "t", "narr": "n", "seconds": 3.0},
        ]})


def test_scene_duration_bounds():
    scenes = [{"idx": i, "layout": "stack", "title": "t", "narr": "n", "seconds": 12.0} for i in range(1, 9)]
    LessonScript.model_validate({"scenes": scenes})  # 8×12=96s 合法（上限内）
    with pytest.raises(ValidationError):
        _Scene.model_validate({"idx": 1, "layout": "stack", "title": "t", "narr": "n", "seconds": 13.0})


def _script(layout: str, elements: list[dict]) -> LessonScript:
    return LessonScript.model_validate({"scenes": [
        {"idx": 1, "layout": layout, "title": "布局烟测", "narr": "验证布局求解。", "seconds": 4.0,
         "elements": elements},
        {"idx": 2, "layout": "focus", "title": "收束", "narr": "回到主线。", "seconds": 3.0},
    ]})


def test_solve_layout_chain_two_rows():
    els = [{"kind": "node", "label": f"N{i}", "tone": "primary", "action": "enter", "at": 0.2 * i}
           for i in range(7)]
    places = _solve_layout(_script("chain", els).scenes[0])
    assert len(places) == 7
    ys = {p.rect[1] for p in places}
    assert len(ys) == 2  # >5 节点折两行


def test_solve_layout_grid_rows():
    els = [{"kind": "table", "label": "维度" if i == 0 else f"维度{i}",
            "sub": "TCP｜UDP", "tone": "primary", "action": "enter", "at": 0.3 * i}
           for i in range(4)]
    places = _solve_layout(_script("grid", els).scenes[0])
    assert places[0].slot == "thead"
    assert all(p.slot == "trow" for p in places[1:])
    assert len(places) == 4


def test_solve_layout_focus_single_and_venn():
    single = _solve_layout(_script("focus", [
        {"kind": "card", "label": "唯一主体", "tone": "primary", "action": "pulse", "at": 0.0},
    ]).scenes[0])
    assert len(single) == 1 and single[0].rect[2] == 720  # 单主体居中大卡
    venn = _solve_layout(_script("focus", [
        {"kind": "venn", "label": "概念A", "sub": "概念B", "tone": "primary", "action": "enter", "at": 0.0},
        {"kind": "badge", "label": "共同点", "tone": "accent", "action": "enter", "at": 1.0},
    ]).scenes[0])
    assert venn[0].slot == "venn"


def _fonts_path() -> Path | None:
    from app.jobs.tasks.gen_media import _fontfile

    return _fontfile()


def test_scene_frame_renders_visible_elements():
    fpath = _fonts_path()
    if fpath is None:
        pytest.skip("本机缺可渲染字体，跳过帧烟测")
    fonts = load_fonts(fpath)
    sc = _script("focus", [
        {"kind": "card", "label": "中心主体卡", "sub": "副文标注", "tone": "primary", "action": "enter", "at": 0.5},
    ]).scenes[0]
    before = scene_frame(sc, 0.2, fonts, "video").convert("RGB")   # 元素未入场
    after = scene_frame(sc, 2.0, fonts, "video").convert("RGB")    # 元素已入场
    assert before.size == (W, H) and after.size == (W, H)
    assert before.getpixel((640, 360)) != after.getpixel((640, 360))  # 入场后画面出现主体卡


def test_iter_frames_count_matches_duration():
    fpath = _fonts_path()
    if fpath is None:
        pytest.skip("本机缺可渲染字体，跳过帧烟测")
    fonts = load_fonts(fpath)
    script = _script("stack", [
        {"kind": "list", "label": "第一步", "sub": "怎么做", "tone": "primary", "action": "enter", "at": 0.4},
        {"kind": "list", "label": "第二步", "sub": "为什么在这", "tone": "accent", "action": "enter", "at": 1.4},
    ])
    total = sum(round(sc.seconds * FPS) for sc in script.scenes)
    assert len(list(iter_script_frames(script, fonts, "animation"))) == total


def test_render_script_smoke(tmp_path: Path):
    if _fonts_path() is None:
        pytest.skip("本机缺可渲染字体，跳过真渲染烟测")
    if subprocess.run(["where", "ffmpeg"], capture_output=True).returncode != 0:
        pytest.skip("本机无 ffmpeg，跳过真渲染烟测")
    script = _script("chain", [
        {"kind": "node", "label": "A", "sub": "起点", "tone": "primary", "action": "enter", "at": 0.4},
        {"kind": "arrow", "label": "导致", "tone": "muted", "action": "grow", "at": 1.2},
        {"kind": "node", "label": "B", "sub": "结果", "tone": "accent", "action": "enter", "at": 2.0},
    ])
    out = tmp_path / "smoke.webm"
    from app.jobs.tasks.gen_media import _fontfile

    render_script(script, out, mode="animation", font=_fontfile(), ffmpeg="ffmpeg")
    assert out.is_file() and out.stat().st_size > 100
