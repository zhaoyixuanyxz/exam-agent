"""Color knowledge-point explanation PDF from an existing analysis."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from fpdf import FPDF

from app.models.schemas import KnowledgeAnalysisResult
from app.services.fonts import resolve_kaiti_font

# 统一柔和天蓝底（不再按块轮换彩虹色）；保留元组形态以兼容旧测试导入。
BLOCK_FILLS = ((230, 240, 252),)
PAGE_GRADIENT = ((240, 248, 255), (245, 243, 255))  # 页顶→页底浅蓝到浅紫

TIMEOUT_MESSAGE = "连接超时建议重试"


class KnowledgePdfTimeout(Exception):
    def __init__(self, stored: bool):
        self.stored = stored
        super().__init__(TIMEOUT_MESSAGE)


def store_knowledge_pdf(*, already_stored: bool, write_pdf: Callable[[], None]) -> str:
    if already_stored:
        return "skip"
    try:
        write_pdf()
    except KnowledgePdfTimeout:
        raise KnowledgePdfTimeout(stored=False) from None
    return "stored"


def knowledge_pdf_blocks(ka: KnowledgeAnalysisResult, alignment: dict) -> dict:
    g1 = alignment.get("grade_min", "")
    g2 = alignment.get("grade_max", "")
    sub = alignment.get("subject", "")
    title = f"{g1}～{g2} · {sub} · {ka.theme_title}"
    orders_by_key: dict[str, list[int]] = {}
    for mapping in ka.mappings:
        key = (mapping.knowledge_point_key or "").strip()
        if not key:
            continue
        orders_by_key.setdefault(key, []).append(int(mapping.question_order))
    points = []
    for point in ka.knowledge_points:
        points.append(
            {
                "name": point.name,
                "summary": point.summary,
                "orders": orders_by_key.get(point.key, []),
            }
        )
    return {"title": title, "points": points}


def _question_labels(orders: list[int]) -> str:
    return "、".join(f"第 {n} 题" for n in orders)


def _paint_page_gradient(pdf: FPDF) -> None:
    """整页统一渐变底（浅蓝→浅紫），考点块再用同一浅底色。"""
    top, bottom = PAGE_GRADIENT
    steps = 48
    page_h = float(pdf.h)
    page_w = float(pdf.w)
    band = page_h / steps
    for i in range(steps):
        t = i / max(steps - 1, 1)
        r = int(top[0] + (bottom[0] - top[0]) * t)
        g = int(top[1] + (bottom[1] - top[1]) * t)
        b = int(top[2] + (bottom[2] - top[2]) * t)
        pdf.set_fill_color(r, g, b)
        pdf.rect(0, i * band, page_w, band + 0.5, style="F")


def render_knowledge_pdf(payload: dict, path: Path) -> None:
    font_path = resolve_kaiti_font()
    pdf = FPDF(format="A4")
    pdf.set_margins(16, 18, 16)
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_font(family="KaiTi", fname=font_path.as_posix())
    pdf.add_page()
    _paint_page_gradient(pdf)

    width = pdf.epw
    pdf.set_text_color(30, 30, 30)
    pdf.set_font("KaiTi", "", 16)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(width, 10, str(payload.get("title") or ""), align="L")
    pdf.ln(4)

    line_h = 8.0
    pad = 3.0
    gap = 4.0
    inner_w = width - 2 * pad
    block_fill = BLOCK_FILLS[0]
    pdf.set_font("KaiTi", "", 12)
    for point in payload.get("points") or []:
        text = "\n".join(
            part
            for part in (
                str(point.get("name") or ""),
                str(point.get("summary") or ""),
                _question_labels(point.get("orders") or []),
            )
            if part
        )
        measured = pdf.multi_cell(
            inner_w,
            line_h,
            text,
            align="L",
            dry_run=True,
            output="LINES",
        )
        line_count = len(measured) if measured else 1
        block_h = line_count * line_h + 2 * pad
        if pdf.get_y() + block_h > pdf.page_break_trigger:
            pdf.add_page()
            _paint_page_gradient(pdf)
        x = pdf.l_margin
        y = pdf.get_y()
        pdf.set_fill_color(*block_fill)
        pdf.rect(x, y, width, block_h, style="F")
        pdf.set_xy(x + pad, y + pad)
        pdf.multi_cell(inner_w, line_h, text, align="L")
        pdf.set_xy(pdf.l_margin, y + block_h + gap)

    path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(path.as_posix())
