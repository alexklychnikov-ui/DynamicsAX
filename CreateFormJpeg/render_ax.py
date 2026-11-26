from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .annotate import AnnotateQuery, HitTarget, draw_highlight, match_hit
from .form_design import DetailGroup, FastTabModel, FormDesign, RibbonModel, TabModel, ToolbarButton

ICONS_DIR = Path(__file__).resolve().parent / "icons"
ICON_SIZE = 16
RIBBON_ICON = 28
CONTEXT_BG = (198, 224, 180)
RIBBON_TAB_BG = (245, 245, 245)
RIBBON_BODY = (250, 250, 250)
TOGGLE_ON = (255, 230, 150)

# AX 2012-ish palette (как на скринах)
BG = (240, 240, 240)
WHITE = (255, 255, 255)
GRID_ALT = (245, 248, 252)
HEADER = (250, 250, 250)
LINE = (180, 180, 180)
LINE_DARK = (160, 160, 160)
TITLE_BG = (255, 255, 255)
TOOLBAR_BG = (245, 245, 245)
TAB_ACTIVE = (255, 255, 255)
TAB_IDLE = (232, 232, 232)
SELECT = (51, 153, 255)
SELECT_ROW = (204, 232, 255)
TEXT = (0, 0, 0)
MUTED = (80, 80, 80)
BTN_FACE = (240, 240, 240)
FILE_BTN = (0, 120, 215)
GROUP_TITLE = (0, 0, 0)


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/tahoma.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]
    bold_candidates = [
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/tahomabd.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ]
    paths = bold_candidates if bold else candidates
    for path in paths:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> tuple[int, int]:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0], box[3] - box[1]


def _fit_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int) -> str:
    if max_w <= 8:
        return ""
    if _text_size(draw, text, font)[0] <= max_w:
        return text
    ell = "…"
    s = text
    while s and _text_size(draw, s + ell, font)[0] > max_w:
        s = s[:-1]
    return (s + ell) if s else ""


def _draw_button(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int, int, int],
    label: str,
    font: ImageFont.ImageFont,
    *,
    fill=BTN_FACE,
) -> None:
    x0, y0, x1, y1 = xy
    draw.rectangle([x0, y0, x1, y1], fill=fill, outline=LINE_DARK)
    tw, th = _text_size(draw, label, font)
    draw.text((x0 + (x1 - x0 - tw) // 2, y0 + (y1 - y0 - th) // 2 - 1), label, fill=TEXT, font=font)


def _load_icon(image_id: int | None, size: int = ICON_SIZE) -> Image.Image | None:
    if not image_id:
        return None
    path = ICONS_DIR / f"{image_id}.png"
    if not path.exists():
        return None
    try:
        im = Image.open(path).convert("RGBA")
        return im.resize((size, size), Image.Resampling.LANCZOS)
    except OSError:
        return None


def _glyph_icon(label: str, size: int = RIBBON_ICON) -> Image.Image:
    """AX-подобные глифы, пока нет png из Ax32."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    low = (label or "").lower()
    m = 3
    if "удал" in low:
        d.line([m + 2, m + 2, size - m - 2, size - m - 2], fill=(200, 40, 40), width=3)
        d.line([size - m - 2, m + 2, m + 2, size - m - 2], fill=(200, 40, 40), width=3)
    elif "правк" in low or "edit" in low:
        d.rectangle([m + 2, m + 4, size - m - 8, size - m - 2], outline=(60, 100, 160), width=2)
        d.line([size - m - 10, m + 2, size - m - 2, m + 10], fill=(220, 160, 40), width=3)
    elif "строк" in low:
        for i in range(4):
            yy = m + 4 + i * 5
            d.line([m + 2, yy, size - m - 2, yy], fill=(70, 110, 170), width=2)
    elif "заголов" in low:
        d.rectangle([m, m + 2, size - m, size - m], outline=(70, 110, 170), width=2)
        d.rectangle([m, m + 2, size - m, m + 10], fill=(90, 140, 200))
    elif "итог" in low or "сумм" in low:
        d.text((m + 2, m), "Σ", fill=(40, 90, 160))
    elif "влож" in low or "paper" in low:
        d.line([size // 2, m + 2, size // 2, size - m - 4], fill=(120, 120, 120), width=3)
        d.arc([m + 4, size - m - 14, size - m - 4, size - m], 0, 180, fill=(120, 120, 120), width=2)
    elif "создать" in low or "заказ на пок" in low or "покупк" in low:
        d.rectangle([m + 4, m + 2, size - m - 2, size - m - 2], outline=(60, 120, 60), width=2)
        d.line([size // 2, m + 6, size // 2, size - m - 6], fill=(40, 160, 40), width=3)
        d.line([m + 6, size // 2, size - m - 6, size // 2], fill=(40, 160, 40), width=3)
    elif "продаж" in low:
        d.polygon(
            [(m + 2, size - m - 2), (size // 2, m + 2), (size - m - 2, size - m - 2)],
            outline=(60, 100, 160),
        )
    elif "копир" in low or "из всех" in low or "из журнала" in low or "журнал" in low:
        d.rectangle([m, m + 4, size - m - 6, size - m], outline=(100, 100, 100), width=2)
        d.rectangle([m + 5, m, size - m, size - m - 5], outline=(60, 100, 160), width=2)
    elif "шаблон" in low:
        d.rectangle([m + 2, m + 2, size - m - 2, size - m - 2], outline=(140, 100, 40), width=2)
        d.line([m + 6, m + 10, size - m - 6, m + 10], fill=(140, 100, 40), width=2)
        d.line([m + 6, m + 16, size - m - 6, m + 16], fill=(140, 100, 40), width=2)
    else:
        d.rounded_rectangle([m, m, size - m, size - m], radius=3, outline=(100, 130, 170), width=2)
        d.ellipse([size // 2 - 3, size // 2 - 3, size // 2 + 3, size // 2 + 3], fill=(100, 130, 170))
    return im


def _btn_icon(btn: ToolbarButton, size: int = RIBBON_ICON) -> Image.Image:
    return _load_icon(btn.image_id, size) or _glyph_icon(btn.label, size)


def _as_toolbar_button(item: ToolbarButton | str) -> ToolbarButton:
    return item if isinstance(item, ToolbarButton) else ToolbarButton(str(item))


def _draw_ribbon(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    ribbon: RibbonModel,
    *,
    x0: int,
    y0: int,
    x1: int,
    font: ImageFont.ImageFont,
    font_sm: ImageFont.ImageFont,
    font_bold: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
) -> int:
    """Вкладки ActionPane + крупные кнопки групп. Возвращает y после ribbon."""
    tab_h = 26
    body_h = 92
    # лёгкий градиент-имитация
    draw.rectangle([x0, y0, x1, y0 + tab_h], fill=(232, 236, 242), outline=LINE)
    file_w = 56
    draw.rectangle([x0 + 2, y0 + 2, x0 + file_w, y0 + tab_h - 1], fill=FILE_BTN, outline=LINE_DARK)
    draw.text((x0 + 14, y0 + 6), "Файл", fill=WHITE, font=font_bold)
    tx = x0 + file_w + 4
    for i, name in enumerate(ribbon.tabs[:9]):
        tw, _ = _text_size(draw, name, font_sm)
        tw += 16
        active = i == ribbon.active_tab
        fill = WHITE if active else (232, 236, 242)
        box = (tx, y0 + (1 if active else 3), tx + tw, y0 + tab_h)
        draw.rectangle([*box], fill=fill, outline=LINE if active else (232, 236, 242))
        draw.text((tx + 8, y0 + 6), name, fill=TEXT, font=font_bold if active else font_sm)
        if hits is not None:
            hits.append(HitTarget(kind="tab", key=name, label=name, box=box))
        tx += tw + 1

    by = y0 + tab_h
    draw.rectangle([x0, by, x1, by + body_h], fill=(248, 249, 252), outline=LINE)
    bx = x0 + 6
    tiny = _font(9)
    for gi, group in enumerate(ribbon.groups):
        if bx > x1 - 70:
            break
        group_x0 = bx
        big_btns = [b for b in group.buttons if b.big]
        small_btns = [b for b in group.buttons if not b.big]

        # текстовые ссылки без иконки (ВСД…)
        ly = by + 3
        if group.links:
            lx = bx
            for link in group.links[:3]:
                lt = _fit_text(draw, link, tiny, 90)
                tw, _ = _text_size(draw, lt, tiny)
                draw.text((lx, ly), lt, fill=(0, 90, 180), font=tiny)
                lx += tw + 10
            icon_top = by + 18
        else:
            icon_top = by + 8

        # крупные Big
        for btn in big_btns:
            label = btn.label
            words = label.split()
            if len(label) > 16 and len(words) >= 2:
                mid = max(1, len(words) // 2)
                l1 = _fit_text(draw, " ".join(words[:mid]), tiny, 70)
                l2 = _fit_text(draw, " ".join(words[mid:]), tiny, 70)
            else:
                l1 = _fit_text(draw, label, tiny, 72)
                l2 = ""
            bw = 70
            if bx + bw > x1 - 6:
                break
            box = (bx, icon_top, bx + bw, by + body_h - 14)
            if btn.toggled:
                draw.rectangle([*box], fill=TOGGLE_ON, outline=(210, 180, 80))
            icon = _btn_icon(btn, 26)
            img.paste(icon, (bx + (bw - 26) // 2, icon_top + 2), icon)
            ty = icon_top + 30
            draw.text((bx + (bw - _text_size(draw, l1, tiny)[0]) // 2, ty), l1, fill=TEXT, font=tiny)
            if l2:
                draw.text((bx + (bw - _text_size(draw, l2, tiny)[0]) // 2, ty + 11), l2, fill=TEXT, font=tiny)
            if hits is not None:
                hits.append(HitTarget(kind="menu", key=label, label=label, box=box))
            bx += bw + 2

        # compact: столбик 16px слева + текст (Копирование и т.п.)
        if small_btns:
            col_w = 110
            if bx + col_w > x1 - 6:
                col_w = max(80, x1 - 6 - bx)
            sy = by + 10
            for btn in small_btns[:5]:
                if sy > by + body_h - 22:
                    break
                lab = _fit_text(draw, btn.label, tiny, col_w - 22)
                box = (bx, sy, bx + col_w, sy + 18)
                icon = _btn_icon(btn, 14)
                img.paste(icon, (bx + 2, sy + 2), icon)
                draw.text((bx + 20, sy + 3), lab, fill=TEXT, font=tiny)
                if hits is not None:
                    hits.append(HitTarget(kind="menu", key=btn.label, label=btn.label, box=box))
                sy += 18
            bx += col_w + 2

        gw = max(40, bx - group_x0 - 2)
        gcap = _fit_text(draw, group.caption, tiny, gw)
        gtw, _ = _text_size(draw, gcap, tiny)
        draw.text((group_x0 + max(0, (gw - gtw) // 2), by + body_h - 12), gcap, fill=(80, 120, 160), font=tiny)
        if gi < len(ribbon.groups) - 1:
            draw.line([bx + 1, by + 10, bx + 1, by + body_h - 16], fill=(200, 205, 215), width=1)
            bx += 7
    return by + body_h


def _is_check_value(val: str) -> bool:
    return val.strip().lower() in {"1", "true", "yes", "да", "[x]", "☑", "checked"}


def _is_check_col(title: str, field_name: str = "") -> bool:
    col_l = f"{title} {field_name}".lower()
    return any(k in col_l for k in ("разнес", "posted", "active", "актив", "logging", "логир"))


def _draw_menu_popup(
    draw: ImageDraw.ImageDraw,
    items: list[str],
    *,
    anchor: tuple[int, int, int, int],
    font: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
    highlight: str | None = None,
) -> None:
    """Выпадающее меню AX под кнопкой strip/ribbon."""
    if not items:
        return
    ax, _ay, _ax1, ay1 = anchor
    pad_x, row_h = 10, 22
    max_tw = 0
    for it in items:
        tw, _ = _text_size(draw, it, font)
        max_tw = max(max_tw, tw)
    mw = max(120, max_tw + pad_x * 2 + 8)
    mh = 4 + row_h * len(items) + 4
    mx0, my0 = ax, ay1 + 1
    # лёгкая тень
    draw.rectangle([mx0 + 2, my0 + 2, mx0 + mw + 2, my0 + mh + 2], fill=(160, 160, 160))
    draw.rectangle([mx0, my0, mx0 + mw, my0 + mh], fill=WHITE, outline=LINE_DARK)
    y = my0 + 4
    for it in items:
        box = (mx0 + 1, y, mx0 + mw - 1, y + row_h)
        active = bool(highlight) and _norm_menu(highlight) == _norm_menu(it)
        if active:
            draw.rectangle([*box], fill=SELECT_ROW)
        draw.text((mx0 + pad_x, y + 3), it, fill=TEXT, font=font)
        if hits is not None:
            hits.append(HitTarget(kind="menu", key=it, label=it, box=box, meta={"popup": True}))
        y += row_h


def _norm_menu(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _toolbar_btn_width(
    draw: ImageDraw.ImageDraw,
    btn: ToolbarButton,
    font: ImageFont.ImageFont,
) -> int:
    icon = _load_icon(btn.image_id)
    tw, _ = _text_size(draw, btn.label, font)
    icon_gap = (ICON_SIZE + 6) if icon else 0
    caret = 10 if btn.has_submenu else 0
    return max(56, tw + 14 + icon_gap + caret)


def _draw_one_toolbar_button(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    btn: ToolbarButton,
    *,
    x: int,
    y: int,
    bw: int,
    font: ImageFont.ImageFont,
    flat: bool,
    index: int,
) -> tuple[int, int, int, int]:
    box = (x, y + 5, x + bw, y + 28)
    label = btn.label
    icon = _load_icon(btn.image_id)
    icon_gap = (ICON_SIZE + 6) if icon else 0
    if flat:
        tx = x + 4
        if icon is not None:
            img.paste(icon, (x + 2, y + 9), icon)
            tx = x + 2 + icon_gap
        draw.text((tx, y + 9), label, fill=TEXT, font=font)
        if btn.has_submenu:
            cx = x + bw - 8
            cy = y + 14
            draw.polygon([(cx - 4, cy - 2), (cx + 4, cy - 2), (cx, cy + 4)], fill=MUTED)
    else:
        fill = FILE_BTN if index == 0 and label.lower().startswith("файл") else BTN_FACE
        fg = WHITE if fill == FILE_BTN else TEXT
        draw.rectangle([*box], fill=fill, outline=LINE_DARK)
        tx = x + 8
        if icon is not None:
            img.paste(icon, (x + 5, y + 9), icon)
            tx = x + 5 + icon_gap
        draw.text((tx, y + 9), label, fill=fg, font=font)
        if btn.has_submenu:
            cx = x + bw - 10
            cy = y + 14
            draw.polygon([(cx - 4, cy - 2), (cx + 4, cy - 2), (cx, cy + 4)], fill=MUTED)
        if not icon and label.lower().startswith("создать"):
            draw.ellipse([x + bw - 16, y + 10, x + bw - 6, y + 20], fill=(255, 200, 0), outline=(180, 120, 0))
        if not icon and label.lower().startswith("удалить"):
            draw.line([x + bw - 15, y + 11, x + bw - 7, y + 19], fill=(200, 0, 0), width=2)
            draw.line([x + bw - 7, y + 11, x + bw - 15, y + 19], fill=(200, 0, 0), width=2)
    return box


def _draw_toolbar_buttons(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    buttons: list[ToolbarButton] | list[str],
    *,
    x: int,
    y: int,
    font: ImageFont.ImageFont,
    font_bold: ImageFont.ImageFont,
    right_limit: int,
    hits: list[HitTarget] | None = None,
    flat: bool = False,
    prefer: str | None = None,
) -> list[tuple[ToolbarButton, tuple[int, int, int, int]]]:
    """flat=True — Journal Strip: без рамки, ▾ если has_submenu. Возвращает (btn, box)."""
    laid: list[tuple[ToolbarButton, tuple[int, int, int, int]]] = []
    prefer_n = _norm_menu(prefer) if prefer else ""
    prefer_btn: ToolbarButton | None = None
    gap = 6 if flat else 4

    # кнопка/родитель для --menu: всегда влезает в strip
    if prefer_n:
        for raw in buttons:
            btn = _as_toolbar_button(raw)
            if _norm_menu(btn.label) == prefer_n or prefer_n in _norm_menu(btn.label):
                prefer_btn = btn
                break
            if any(_norm_menu(it) == prefer_n or prefer_n in _norm_menu(it) for it in btn.menu_items):
                prefer_btn = btn
                break

    reserve = 0
    if prefer_btn is not None:
        reserve = _toolbar_btn_width(draw, prefer_btn, font) + gap

    for i, raw in enumerate(buttons):
        btn = _as_toolbar_button(raw)
        if prefer_btn is not None and btn.label == prefer_btn.label:
            continue  # нарисуем в конце, гарантированно
        bw = _toolbar_btn_width(draw, btn, font)
        if x + bw + reserve > right_limit:
            break
        box = _draw_one_toolbar_button(
            img, draw, btn, x=x, y=y, bw=bw, font=font, flat=flat, index=i
        )
        if hits is not None:
            hits.append(HitTarget(kind="menu", key=btn.label, label=btn.label, box=box))
        laid.append((btn, box))
        x += bw + gap

    if prefer_btn is not None:
        bw = _toolbar_btn_width(draw, prefer_btn, font)
        if x + bw > right_limit:
            x = max(8, right_limit - bw)
        box = _draw_one_toolbar_button(
            img, draw, prefer_btn, x=x, y=y, bw=bw, font=font, flat=flat, index=len(laid)
        )
        if hits is not None:
            hits.append(
                HitTarget(kind="menu", key=prefer_btn.label, label=prefer_btn.label, box=box)
            )
        laid.append((prefer_btn, box))
    return laid


def _draw_grid(
    draw: ImageDraw.ImageDraw,
    design: FormDesign,
    *,
    grid_left: int,
    grid_right: int,
    grid_top: int,
    content_bottom: int,
    font_sm: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
) -> None:
    cols = design.grid_columns
    rows = design.sample_rows
    show_check = design.checkbox_column
    row_h = 22
    header_h = 22
    fields = design.primary_grid.fields if design.primary_grid else []

    n = max(1, len(cols))
    check_w = 28 if show_check else 0
    usable = grid_right - grid_left - check_w
    weights = [1.0] * n
    if n >= 4:
        weights[-1] = 1.6
        weights[0] = 1.1
    total_w = sum(weights)
    col_widths = [int(usable * w / total_w) for w in weights]
    col_widths[-1] += usable - sum(col_widths)

    x = grid_left
    draw.rectangle([grid_left, grid_top, grid_right, grid_top + header_h], fill=HEADER, outline=LINE)
    if show_check:
        draw.rectangle([x, grid_top, x + check_w, grid_top + header_h], outline=LINE)
        x += check_w
    for i, col in enumerate(cols):
        x1 = x + col_widths[i]
        draw.rectangle([x, grid_top, x1, grid_top + header_h], outline=LINE, fill=HEADER)
        draw.text((x + 4, grid_top + 4), _fit_text(draw, col, font_sm, col_widths[i] - 8), fill=TEXT, font=font_sm)
        if hits is not None:
            fname = fields[i].name if i < len(fields) else col
            hits.append(
                HitTarget(
                    kind="field",
                    key=fname,
                    label=col,
                    box=(x, grid_top, x1, grid_top + header_h),
                    meta={"name": fname, "title": col},
                )
            )
        x = x1

    fy = grid_top + header_h
    draw.rectangle([grid_left, fy, grid_right, fy + row_h], fill=WHITE, outline=LINE)
    x = grid_left
    if show_check:
        draw.rectangle([x, fy, x + check_w, fy + row_h], outline=LINE, fill=WHITE)
        x += check_w
    posted_filter = design.profile.get("posted_filter_value")
    for i, col in enumerate(cols):
        x1 = x + col_widths[i]
        draw.rectangle([x, fy, x1, fy + row_h], outline=LINE, fill=WHITE)
        if posted_filter and ("разнес" in col.lower() or col.lower() == "posted"):
            draw.text((x + 4, fy + 4), str(posted_filter), fill=TEXT, font=font_sm)
            draw.polygon([(x1 - 12, fy + 8), (x1 - 4, fy + 8), (x1 - 8, fy + 14)], fill=MUTED)
        x = x1

    y_row = fy + row_h
    max_rows = max(0, (content_bottom - y_row - 4) // row_h)
    for r_i in range(max_rows):
        fill = SELECT_ROW if r_i == 0 else (WHITE if r_i % 2 == 0 else GRID_ALT)
        draw.rectangle([grid_left, y_row, grid_right, y_row + row_h], fill=fill, outline=LINE)
        x = grid_left
        if show_check:
            draw.rectangle([x, y_row, x + check_w, y_row + row_h], outline=LINE, fill=fill)
            draw.rectangle([x + 8, y_row + 5, x + 20, y_row + 17], outline=LINE_DARK, fill=WHITE)
            x += check_w
        row = rows[r_i] if r_i < len(rows) else [""] * n
        for i in range(n):
            x1 = x + col_widths[i]
            draw.rectangle([x, y_row, x1, y_row + row_h], outline=LINE)
            val = "" if i >= len(row) else str(row[i])
            fname = fields[i].name if i < len(fields) else ""
            if _is_check_col(cols[i], fname):
                draw.rectangle([x + 10, y_row + 5, x + 22, y_row + 17], outline=LINE_DARK, fill=WHITE)
                if _is_check_value(val) or (val.strip().lower() in {"да"} and r_i % 2):
                    # enum NoYes «Да» тоже чек
                    checked = _is_check_value(val) or val.strip().lower() == "да"
                if checked:
                    draw.line([x + 12, y_row + 11, x + 15, y_row + 15], fill=(0, 128, 0), width=2)
                    draw.line([x + 15, y_row + 15, x + 20, y_row + 7], fill=(0, 128, 0), width=2)
            else:
                draw.text(
                    (x + 4, y_row + 4),
                    _fit_text(draw, val, font_sm, col_widths[i] - 8),
                    fill=TEXT,
                    font=font_sm,
                )
            x = x1
        if r_i == 0:
            draw.rectangle([grid_left, y_row, grid_right, y_row + row_h], outline=SELECT)
        y_row += row_h

    sb_x = grid_right
    draw.rectangle([sb_x, grid_top, sb_x + 14, content_bottom - 2], fill=HEADER, outline=LINE)
    draw.rectangle([sb_x + 2, grid_top + 20, sb_x + 12, grid_top + 80], fill=(200, 200, 200), outline=LINE)


def _draw_detail_group(
    draw: ImageDraw.ImageDraw,
    group: DetailGroup,
    *,
    x: int,
    y: int,
    width: int,
    font: ImageFont.ImageFont,
    font_bold: ImageFont.ImageFont,
    font_sm: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
) -> int:
    draw.text((x, y), group.title, fill=GROUP_TITLE, font=font_bold)
    y += 22
    # метки и edit с жёстким зазором — текст никогда не заходит на контрол
    gap = 14
    min_edit = 120
    need = 0
    for f in group.fields:
        need = max(need, _text_size(draw, f.title, font_sm)[0])
    label_w = min(need + 4, max(80, width - min_edit - gap))
    edit_x = x + label_w + gap
    edit_w = max(min_edit, width - label_w - gap)
    for i, field in enumerate(group.fields):
        val = group.values[i] if i < len(group.values) else ""
        # sample вида Field_1 на parameters/TOC — пустое, как на живой форме
        if val and field.kind in {"STRING", "STR"} and val.rsplit("_", 1)[-1].isdigit() and val.startswith(field.name[:8] if field.name else "\0"):
            val = ""
        elif val and field.kind in {"STRING", "STR"} and val.endswith("_1") and field.name and field.name in val:
            val = ""
        row_y = y
        label = _fit_text(draw, field.title, font_sm, max(8, label_w - 2))
        draw.text((x, y + 3), label, fill=TEXT, font=font_sm)
        is_boolish = field.kind == "ENUM" and any(
            k in f"{field.name} {field.title}".lower()
            for k in ("не запускать", "учитывать", "active", "check", "block", "control", "контроль")
        )
        if _is_check_col(field.title, field.name) or (is_boolish and val.strip().lower() in {"", "нет", "no", "0", "да", "yes", "1"}):
            draw.rectangle([edit_x, y + 2, edit_x + 14, y + 16], outline=LINE_DARK, fill=WHITE)
            if _is_check_value(val) or val.strip().lower() == "да":
                draw.line([edit_x + 2, y + 9, edit_x + 5, y + 13], fill=(0, 128, 0), width=2)
                draw.line([edit_x + 5, y + 13, edit_x + 11, y + 5], fill=(0, 128, 0), width=2)
            # hit: метка+чек, но без растягивания через весь gap
            hit_box = (x, row_y, edit_x + 18, row_y + 20)
        else:
            ew = min(edit_w, 280 if field.kind in {"INT", "INT64", "REAL", "ENUM"} else edit_w)
            draw.rectangle([edit_x, y, edit_x + ew, y + 20], fill=WHITE, outline=LINE_DARK)
            draw.text((edit_x + 4, y + 3), _fit_text(draw, val, font_sm, ew - 8), fill=TEXT, font=font_sm)
            if field.kind == "ENUM" or "type" in field.name.lower() or "mode" in field.name.lower():
                draw.polygon(
                    [(edit_x + ew - 12, y + 7), (edit_x + ew - 4, y + 7), (edit_x + ew - 8, y + 13)],
                    fill=MUTED,
                )
            # обводка: вся метка + edit (после расширения label_w)
            hit_box = (x, row_y, edit_x + ew, row_y + 20)
        if hits is not None:
            hits.append(
                HitTarget(
                    kind="field",
                    key=field.name,
                    label=field.title,
                    box=hit_box,
                    meta={"name": field.name, "title": field.title, "group": group.title},
                )
            )
        y += 26
    return y + 10


def _draw_details(
    draw: ImageDraw.ImageDraw,
    tab: TabModel,
    *,
    left: int,
    right: int,
    top: int,
    bottom: int,
    font: ImageFont.ImageFont,
    font_bold: ImageFont.ImageFont,
    font_sm: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
) -> None:
    col_gap = 24
    y_left = top + 12
    y_right = top + 12
    total_w = right - left - col_gap - 16
    # длинные метки слева (TOC Main) — шире левая колонка
    left_share = 0.64 if tab.left_groups and tab.right_groups else 0.5
    left_w = int(total_w * left_share) if tab.right_groups else total_w
    right_w = total_w - left_w if tab.right_groups else 0
    mid = left + 12 + left_w + col_gap
    for g in tab.left_groups:
        if y_left > bottom - 40:
            break
        y_left = _draw_detail_group(
            draw,
            g,
            x=left + 12,
            y=y_left,
            width=left_w,
            font=font,
            font_bold=font_bold,
            font_sm=font_sm,
            hits=hits,
        )
    for g in tab.right_groups:
        if y_right > bottom - 40:
            break
        y_right = _draw_detail_group(
            draw,
            g,
            x=mid,
            y=y_right,
            width=max(120, right_w),
            font=font,
            font_bold=font_bold,
            font_sm=font_sm,
            hits=hits,
        )


def _draw_sld(
    draw: ImageDraw.ImageDraw,
    design: FormDesign,
    *,
    left: int,
    right: int,
    top: int,
    bottom: int,
    font: ImageFont.ImageFont,
    font_bold: ImageFont.ImageFont,
    font_sm: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
) -> None:
    sld = design.sld
    if not sld:
        return
    split_x = left + int((right - left) * 0.34)
    # left list
    draw.line([split_x, top, split_x, bottom], fill=LINE_DARK, width=2)
    if sld.list_grid:
        _draw_grid(
            draw,
            design,
            grid_left=left + 4,
            grid_right=split_x - 6,
            grid_top=top + 4,
            content_bottom=bottom - 2,
            font_sm=font_sm,
            hits=hits,
        )

    # right details
    x = split_x + 10
    y = top + 8
    max_w = right - x - 8

    # details header fields
    for i, field in enumerate(sld.header_fields):
        val = sld.header_values[i] if i < len(sld.header_values) else ""
        row_y = y
        draw.text((x, y + 3), field.title, fill=TEXT, font=font_sm)
        ew = min(320, max_w - 160)
        draw.rectangle([x + 150, y, x + 150 + ew, y + 20], fill=WHITE, outline=LINE_DARK)
        draw.text((x + 154, y + 3), _fit_text(draw, val, font_sm, ew - 8), fill=TEXT, font=font_sm)
        if hits is not None:
            hits.append(
                HitTarget(
                    kind="field",
                    key=field.name,
                    label=field.title,
                    box=(x, row_y, x + 150 + ew, row_y + 20),
                    meta={"name": field.name, "title": field.title},
                )
            )
        y += 26
    if sld.header_fields:
        y += 6

    for ft in sld.fast_tabs:
        if y > bottom - 50:
            break
        y = _draw_fast_tab(
            draw,
            ft,
            design=design,
            x=x,
            y=y,
            width=max_w,
            bottom=bottom,
            font=font,
            font_bold=font_bold,
            font_sm=font_sm,
            hits=hits,
        )


def _draw_fast_tab(
    draw: ImageDraw.ImageDraw,
    ft: FastTabModel,
    *,
    design: FormDesign,
    x: int,
    y: int,
    width: int,
    bottom: int,
    font: ImageFont.ImageFont,
    font_bold: ImageFont.ImageFont,
    font_sm: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
) -> int:
    # FastTab header bar
    bar_h = 22
    bar_box = (x, y, x + width, y + bar_h)
    draw.rectangle([*bar_box], fill=(230, 236, 242), outline=LINE)
    draw.polygon([(x + 8, y + 8), (x + 16, y + 8), (x + 12, y + 14)], fill=MUTED)
    draw.text((x + 22, y + 3), ft.caption, fill=TEXT, font=font_bold)
    if hits is not None:
        hits.append(HitTarget(kind="fasttab", key=ft.name, label=ft.caption, box=bar_box))
    y += bar_h + 6

    for g in ft.groups:
        if y > bottom - 40:
            return y
        y = _draw_detail_group(
            draw,
            g,
            x=x + 8,
            y=y,
            width=width - 16,
            font=font,
            font_bold=font_bold,
            font_sm=font_sm,
            hits=hits,
        )

    for i, field in enumerate(ft.extra_fields):
        if y > bottom - 40:
            return y
        val = ft.extra_values[i] if i < len(ft.extra_values) else ""
        row_y = y
        draw.text((x + 8, y + 3), field.title, fill=TEXT, font=font_sm)
        if field.name.lower() == "connectionstring" or len(val) > 60:
            eh = 48
            draw.rectangle([x + 8, y + 20, x + width - 16, y + 20 + eh], fill=WHITE, outline=LINE_DARK)
            draw.text((x + 12, y + 24), _fit_text(draw, val, font_sm, width - 40), fill=TEXT, font=font_sm)
            hit_box = (x + 8, row_y, x + width - 16, row_y + 20 + eh)
            y += 20 + eh + 8
        elif _is_check_col(field.title, field.name):
            draw.rectangle([x + 160, y + 2, x + 174, y + 16], outline=LINE_DARK, fill=WHITE)
            if _is_check_value(val) or val.strip().lower() == "да":
                draw.line([x + 162, y + 9, x + 165, y + 13], fill=(0, 128, 0), width=2)
                draw.line([x + 165, y + 13, x + 171, y + 5], fill=(0, 128, 0), width=2)
            hit_box = (x + 8, row_y, x + 180, row_y + 20)
            y += 24
        else:
            ew = min(280, width - 170)
            draw.rectangle([x + 160, y, x + 160 + ew, y + 20], fill=WHITE, outline=LINE_DARK)
            draw.text((x + 164, y + 3), _fit_text(draw, val, font_sm, ew - 8), fill=TEXT, font=font_sm)
            hit_box = (x + 8, row_y, x + 160 + ew, row_y + 20)
            y += 26
        if hits is not None:
            hits.append(
                HitTarget(
                    kind="field",
                    key=field.name,
                    label=field.title,
                    box=hit_box,
                    meta={"name": field.name, "title": field.title},
                )
            )

    if ft.nested_toolbar:
        bx = x + 8
        for lab in ft.nested_toolbar[:6]:
            tw, _ = _text_size(draw, lab, font_sm)
            bw = max(60, tw + 14)
            box = (bx, y, bx + bw, y + 22)
            draw.rectangle([*box], fill=BTN_FACE, outline=LINE_DARK)
            draw.text((bx + 6, y + 4), lab, fill=TEXT, font=font_sm)
            if hits is not None:
                hits.append(HitTarget(kind="menu", key=lab, label=lab, box=box))
            bx += bw + 4
        y += 28

    if ft.nested_tabs:
        tx = x + 8
        for i, name in enumerate(ft.nested_tabs):
            tw, _ = _text_size(draw, name, font_sm)
            tw += 18
            active = i == ft.nested_active
            fill = TAB_ACTIVE if active else TAB_IDLE
            box = (tx, y, tx + tw, y + 20)
            draw.rectangle([*box], fill=fill, outline=LINE)
            draw.text((tx + 8, y + 3), name, fill=TEXT, font=font_bold if active else font_sm)
            if hits is not None:
                hits.append(HitTarget(kind="nested_tab", key=name, label=name, box=box))
            tx += tw + 2
        y += 24

    if ft.nested_grid and ft.nested_grid.fields:
        cols = [f.title for f in ft.nested_grid.fields]
        rows = ft.nested_grid.rows
        grid_left = x + 4
        grid_right = x + width - 8
        n = max(1, len(cols))
        usable = grid_right - grid_left
        col_w = max(40, usable // n)
        widths = [col_w] * n
        widths[-1] += usable - sum(widths)
        header_h = 20
        row_h = 20
        draw.rectangle([grid_left, y, grid_right, y + header_h], fill=HEADER, outline=LINE)
        cx = grid_left
        for i, col in enumerate(cols):
            box = (cx, y, cx + widths[i], y + header_h)
            draw.rectangle([*box], outline=LINE, fill=HEADER)
            draw.text((cx + 3, y + 3), _fit_text(draw, col, font_sm, widths[i] - 6), fill=TEXT, font=font_sm)
            if hits is not None:
                fname = ft.nested_grid.fields[i].name
                hits.append(
                    HitTarget(
                        kind="field",
                        key=fname,
                        label=col,
                        box=box,
                        meta={"name": fname, "title": col},
                    )
                )
            cx += widths[i]
        y += header_h
        for r_i, row in enumerate(rows[:3]):
            fill = SELECT_ROW if r_i == 0 else WHITE
            draw.rectangle([grid_left, y, grid_right, y + row_h], fill=fill, outline=LINE)
            cx = grid_left
            for i in range(n):
                draw.rectangle([cx, y, cx + widths[i], y + row_h], outline=LINE)
                val = str(row[i]) if i < len(row) else ""
                fname = ft.nested_grid.fields[i].name if i < len(ft.nested_grid.fields) else ""
                if _is_check_col(cols[i], fname):
                    draw.rectangle([cx + 8, y + 4, cx + 20, y + 16], outline=LINE_DARK, fill=WHITE)
                    if _is_check_value(val) or val.strip().lower() == "да":
                        draw.line([cx + 10, y + 10, cx + 13, y + 14], fill=(0, 128, 0), width=2)
                        draw.line([cx + 13, y + 14, cx + 18, y + 6], fill=(0, 128, 0), width=2)
                else:
                    draw.text((cx + 3, y + 3), _fit_text(draw, val, font_sm, widths[i] - 6), fill=TEXT, font=font_sm)
                cx += widths[i]
            y += row_h
        y += 10

    return y + 8


def _draw_toc(
    draw: ImageDraw.ImageDraw,
    design: FormDesign,
    tab: TabModel,
    *,
    left: int,
    right: int,
    top: int,
    bottom: int,
    font: ImageFont.ImageFont,
    font_bold: ImageFont.ImageFont,
    font_sm: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
) -> None:
    """NumberSeq-style: заголовок + grid (TOCTopicList)."""
    y = top + 10
    if tab.header_text:
        draw.text((left + 14, y), tab.header_text, fill=TEXT, font=font_bold)
        y += 28
        draw.line([left + 12, y, right - 12, y], fill=LINE)
        y += 8

    help_h = 36 if tab.help_text else 0
    grid_bottom = bottom - help_h - 4
    _draw_grid(
        draw,
        design,
        grid_left=left + 4,
        grid_right=right - 16,
        grid_top=y,
        content_bottom=grid_bottom,
        font_sm=font_sm,
        hits=hits,
    )
    if tab.help_text:
        draw.text((left + 14, bottom - 28), tab.help_text, fill=MUTED, font=font_sm)


def _draw_toc_nav(
    draw: ImageDraw.ImageDraw,
    design: FormDesign,
    *,
    left: int,
    right: int,
    top: int,
    bottom: int,
    font: ImageFont.ImageFont,
    font_bold: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
) -> None:
    """Левое меню Style=TableOfContents / VerticalTabs."""
    draw.rectangle([left, top, right, bottom], fill=(248, 248, 248), outline=LINE)
    y = top + 10
    for i, name in enumerate(design.tabs):
        active = i == design.active_tab
        row_h = 26
        box = (left + 4, y, right - 4, y + row_h)
        if active:
            draw.rectangle([*box], fill=(230, 242, 255), outline=LINE)
            # синяя точка как на AX TOC
            cx, cy = left + 14, y + row_h // 2
            draw.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=SELECT)
            draw.text((left + 26, y + 5), name, fill=TEXT, font=font_bold)
        else:
            draw.text((left + 26, y + 5), name, fill=TEXT, font=font)
        if hits is not None:
            hits.append(HitTarget(kind="tab", key=name, label=name, box=box))
        y += row_h + 4


def _draw_toc_page(
    draw: ImageDraw.ImageDraw,
    design: FormDesign,
    tab: TabModel,
    *,
    left: int,
    right: int,
    top: int,
    bottom: int,
    font: ImageFont.ImageFont,
    font_bold: ImageFont.ImageFont,
    font_sm: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
) -> None:
    """Правая панель TOC: MainInstruction + details/grid."""
    draw.rectangle([left, top, right, bottom], fill=WHITE, outline=LINE)
    y = top + 10
    hdr = tab.header_text or tab.caption
    if hdr:
        draw.text((left + 14, y), hdr, fill=TEXT, font=font_bold)
        y += 26
        draw.line([left + 12, y, right - 12, y], fill=LINE)
        y += 8
    if tab.kind == "details":
        _draw_details(
            draw,
            tab,
            left=left,
            right=right,
            top=y,
            bottom=bottom,
            font=font,
            font_bold=font_bold,
            font_sm=font_sm,
            hits=hits,
        )
    elif tab.kind in {"grid", "toc"}:
        if tab.toolbar:
            bx = left + 10
            for lab in tab.toolbar[:4]:
                tw, _ = _text_size(draw, lab, font_sm)
                bw = max(70, tw + 16)
                box = (bx, y, bx + bw, y + 22)
                draw.rectangle([*box], fill=BTN_FACE, outline=LINE_DARK)
                draw.text((bx + 8, y + 4), lab, fill=TEXT, font=font_sm)
                if hits is not None:
                    hits.append(HitTarget(kind="menu", key=lab, label=lab, box=box))
                bx += bw + 4
            y += 28
        _draw_grid(
            draw,
            design,
            grid_left=left + 4,
            grid_right=right - 10,
            grid_top=y,
            content_bottom=bottom - 4,
            font_sm=font_sm,
            hits=hits,
        )


def _draw_dft_header_fasttabs(
    draw: ImageDraw.ImageDraw,
    design: FormDesign,
    *,
    left: int,
    right: int,
    top: int,
    bottom: int,
    font: ImageFont.ImageFont,
    font_bold: ImageFont.ImageFont,
    font_sm: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
) -> None:
    """DFT режим Заголовок: FastTabs."""
    y = top + 4
    width = right - left
    for i, tm in enumerate(design.tab_models):
        if y > bottom - 40:
            break
        bar_h = 22
        bar_box = (left + 4, y, right - 4, y + bar_h)
        active = i == design.active_tab
        draw.rectangle([*bar_box], fill=(230, 236, 242) if not active else (210, 225, 240), outline=LINE)
        if active:
            draw.polygon([(left + 14, y + 8), (left + 22, y + 8), (left + 18, y + 14)], fill=MUTED)
        else:
            draw.polygon([(left + 14, y + 7), (left + 14, y + 15), (left + 20, y + 11)], fill=MUTED)
        draw.text((left + 28, y + 3), tm.caption, fill=TEXT, font=font_bold)
        if hits is not None:
            hits.append(HitTarget(kind="fasttab", key=tm.name, label=tm.caption, box=bar_box))
        y += bar_h + 4
        if not active:
            continue

        cols = tm.col_groups or (
            [tm.left_groups, tm.right_groups] if tm.right_groups else [tm.left_groups]
        )
        cols = [c for c in cols if c]
        if not cols:
            continue
        n = len(cols)
        gap = 16
        usable = width - 24 - gap * (n - 1)
        col_w = max(160, usable // n)
        col_ys = [y] * n
        for ci, groups in enumerate(cols):
            cx = left + 12 + ci * (col_w + gap)
            cy = col_ys[ci]
            for g in groups:
                if cy > bottom - 40:
                    break
                cy = _draw_detail_group(
                    draw,
                    g,
                    x=cx,
                    y=cy,
                    width=col_w,
                    font=font,
                    font_bold=font_bold,
                    font_sm=font_sm,
                    hits=hits,
                )
            col_ys[ci] = cy
        y = max(col_ys) + 8


def _draw_fasttab_bar(
    draw: ImageDraw.ImageDraw,
    *,
    left: int,
    right: int,
    y: int,
    caption: str,
    expanded: bool,
    font_bold: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
) -> int:
    bar_h = 22
    bar_box = (left + 4, y, right - 4, y + bar_h)
    draw.rectangle([*bar_box], fill=(225, 232, 240) if expanded else (235, 238, 242), outline=LINE)
    if expanded:
        draw.polygon([(left + 14, y + 8), (left + 22, y + 8), (left + 18, y + 14)], fill=MUTED)
    else:
        draw.polygon([(left + 14, y + 7), (left + 14, y + 15), (left + 20, y + 11)], fill=MUTED)
    draw.text((left + 28, y + 3), caption, fill=TEXT, font=font_bold)
    if hits is not None:
        hits.append(HitTarget(kind="fasttab", key=caption, label=caption, box=bar_box))
    return y + bar_h + 2


def _draw_dft_lines(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    design: FormDesign,
    *,
    left: int,
    right: int,
    top: int,
    bottom: int,
    font: ImageFont.ImageFont,
    font_bold: ImageFont.ImageFont,
    font_sm: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
) -> None:
    """DFT режим Строка: context + FastTabs (заголовок свёрнут / строки раскрыты)."""
    y = top + 2
    # context: зелёный текст как в AX
    ctx_h = 22
    draw.rectangle([left + 4, y, right - 4, y + ctx_h], fill=WHITE, outline=LINE)
    ctx = design.title
    if "Заказ на покупку:" in ctx:
        ctx = ctx.split("Заказ на покупку:", 1)[-1].strip()
        if ", " in ctx:
            po, vend = ctx.split(", ", 1)
            ctx = f"{po} : {vend}"
    draw.text((left + 12, y + 3), _fit_text(draw, ctx, font_sm, right - left - 140), fill=(40, 120, 40), font=font_bold)
    st = "Открытый заказ"
    sw, _ = _text_size(draw, st, font_sm)
    draw.text((right - 12 - sw, y + 3), st, fill=MUTED, font=font_sm)
    y += ctx_h + 4

    y = _draw_fasttab_bar(
        draw,
        left=left,
        right=right,
        y=y,
        caption="Заголовок заказа на покупку",
        expanded=False,
        font_bold=font_bold,
        hits=hits,
    )
    y = _draw_fasttab_bar(
        draw,
        left=left,
        right=right,
        y=y,
        caption="Строки заказа на покупку",
        expanded=True,
        font_bold=font_bold,
        hits=hits,
    )

    # line toolbar
    if design.line_toolbar:
        bx = left + 10
        for btn in design.line_toolbar[:11]:
            lab = btn.label
            icon = _btn_icon(btn, 14)
            tw, _ = _text_size(draw, lab, font_sm)
            bw = max(52, tw + 22)
            if bx + bw > right - 8:
                break
            box = (bx, y, bx + bw, y + 22)
            draw.rectangle([*box], fill=BTN_FACE, outline=LINE_DARK)
            img.paste(icon, (bx + 3, y + 4), icon)
            draw.text((bx + 20, y + 4), lab, fill=TEXT, font=font_sm)
            if hits is not None:
                hits.append(HitTarget(kind="menu", key=lab, label=lab, box=box))
            bx += bw + 3
        y += 26

    line_tm = design.active_line_tab_model if design.line_tab_models else None
    # раскрывать детали только когда --point навёл на поле строки
    expand_details = bool(line_tm and design.profile.get("_line_tab"))
    # место под детали строки (вкладки + поля)
    details_budget = 168 if expand_details else 28
    grid_bottom = max(y + 70, bottom - details_budget)
    if design.line_grid and design.line_grid.fields:
        _draw_named_grid(
            draw,
            design.line_grid,
            grid_left=left + 4,
            grid_right=right - 4,
            grid_top=y,
            content_bottom=grid_bottom,
            font_sm=font_sm,
            hits=hits,
            checkbox=True,
        )
        y = grid_bottom + 4

    y = _draw_fasttab_bar(
        draw,
        left=left,
        right=right,
        y=y,
        caption="Детали строки",
        expanded=expand_details,
        font_bold=font_bold,
        hits=hits,
    )
    if not expand_details or not line_tm:
        return

    # IndexTabs деталей строки
    tx = left + 8
    tab_h = 20
    for i, tm in enumerate(design.line_tab_models[:12]):
        lab = _fit_text(draw, tm.caption, font_sm, 110)
        tw, _ = _text_size(draw, lab, font_sm)
        bw = tw + 14
        if tx + bw > right - 8:
            break
        active = i == design._active_line_tab
        box = (tx, y, tx + bw, y + tab_h)
        draw.rectangle(
            [*box],
            fill=(255, 255, 255) if active else (235, 238, 242),
            outline=LINE_DARK if active else LINE,
        )
        draw.text((tx + 6, y + 3), lab, fill=TEXT, font=font_sm)
        if hits is not None:
            hits.append(HitTarget(kind="nested_tab", key=tm.name, label=tm.caption, box=box))
        tx += bw + 2
    y += tab_h + 6

    cols = line_tm.col_groups or (
        [line_tm.left_groups, line_tm.right_groups] if line_tm.right_groups else [line_tm.left_groups]
    )
    cols = [c for c in cols if c]
    if not cols:
        return
    n = len(cols)
    gap = 14
    usable = right - left - 24 - gap * (n - 1)
    col_w = max(140, usable // n)
    for ci, groups in enumerate(cols):
        cx = left + 12 + ci * (col_w + gap)
        cy = y
        for g in groups:
            if cy > bottom - 24:
                break
            cy = _draw_detail_group(
                draw,
                g,
                x=cx,
                y=cy,
                width=col_w,
                font=font,
                font_bold=font_bold,
                font_sm=font_sm,
                hits=hits,
            )


def _draw_named_grid(
    draw: ImageDraw.ImageDraw,
    grid,
    *,
    grid_left: int,
    grid_right: int,
    grid_top: int,
    content_bottom: int,
    font_sm: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
    checkbox: bool = False,
) -> None:
    """Упрощённый grid по GridModel (для LineSpec)."""
    from .form_design import GridModel

    assert isinstance(grid, GridModel)
    cols = [f.title for f in grid.fields[:8]]
    rows = [r[:8] for r in (grid.rows or [])[:6]]
    if not cols:
        return
    check_w = 22 if checkbox else 0
    usable = grid_right - grid_left - 4 - check_w
    col_w = max(56, usable // len(cols))
    row_h = 22
    header_h = 22
    draw.rectangle([grid_left, grid_top, grid_right, grid_top + header_h], fill=HEADER, outline=LINE)
    x = grid_left + check_w
    if checkbox:
        draw.rectangle([grid_left + 6, grid_top + 6, grid_left + 16, grid_top + 16], outline=LINE_DARK, fill=WHITE)
    for title in cols:
        draw.line(
            [x, grid_top, x, min(content_bottom, grid_top + header_h + row_h * max(1, len(rows)))],
            fill=LINE,
        )
        draw.text((x + 4, grid_top + 3), _fit_text(draw, title, font_sm, col_w - 8), fill=TEXT, font=font_sm)
        x += col_w
    y = grid_top + header_h
    for ri, row in enumerate(rows):
        if y + row_h > content_bottom:
            break
        fill = SELECT_ROW if ri == 0 else (WHITE if ri % 2 == 0 else GRID_ALT)
        draw.rectangle([grid_left, y, grid_right, y + row_h], fill=fill, outline=LINE)
        if checkbox:
            draw.rectangle([grid_left + 6, y + 6, grid_left + 16, y + 16], outline=LINE_DARK, fill=WHITE)
        x = grid_left + check_w
        for cell in row:
            draw.text((x + 4, y + 3), _fit_text(draw, str(cell), font_sm, col_w - 8), fill=TEXT, font=font_sm)
            x += col_w
        y += row_h
    draw.rectangle([grid_left, grid_top, grid_right, min(y, content_bottom)], outline=LINE)


def _draw_dft(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    design: FormDesign,
    *,
    left: int,
    right: int,
    top: int,
    bottom: int,
    font: ImageFont.ImageFont,
    font_bold: ImageFont.ImageFont,
    font_sm: ImageFont.ImageFont,
    hits: list[HitTarget] | None = None,
) -> None:
    """DetailsFormTransaction: lines (как скрин) или header FastTabs."""
    if design.dft_view == "header":
        _draw_dft_header_fasttabs(
            draw,
            design,
            left=left,
            right=right,
            top=top,
            bottom=bottom,
            font=font,
            font_bold=font_bold,
            font_sm=font_sm,
            hits=hits,
        )
        return
    _draw_dft_lines(
        img,
        draw,
        design,
        left=left,
        right=right,
        top=top,
        bottom=bottom,
        font=font,
        font_bold=font_bold,
        font_sm=font_sm,
        hits=hits,
    )


def render_form_jpeg(
    design: FormDesign,
    out_path: Path,
    *,
    width: int = 1100,
    height: int = 640,
    annotate: list[AnnotateQuery] | None = None,
) -> Path:
    """Рисует макет формы AX + опциональное красное обрамление (--point)."""
    tab = design.active_tab_model
    if design.is_simple_list_details:
        width = max(width, 1280)
        height = max(height, 980)
    elif design.is_details_form_transaction:
        width = max(width, 1400)
        height = max(height, 920)
    elif design.is_table_of_contents:
        width = max(width, 1280)
        height = max(height, 740)
    elif tab and tab.kind == "grid" and any(
        (t.toolbar and len(t.toolbar) >= 4) for t in design.tab_models
    ):
        # Journal Overview: широкий grid + strip
        width = max(width, 1280)
        height = max(height, 720)
    elif tab and tab.kind == "details":
        height = max(height, 700)

    img = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(img)
    font = _font(12)
    font_sm = _font(11)
    font_title = _font(12)
    font_bold = _font(12, bold=True)
    hits: list[HitTarget] = []

    margin = 8
    draw.rectangle([margin, margin, width - margin, height - margin], fill=WHITE, outline=(100, 100, 100), width=1)

    title_h = 28
    draw.rectangle([margin, margin, width - margin, margin + title_h], fill=TITLE_BG, outline=LINE)
    draw.text((margin + 10, margin + 6), design.title, fill=TEXT, font=font_title)
    for i, sym in enumerate(("_", "□", "×")):
        bx = width - margin - 18 - i * 22
        draw.rectangle([bx - 14, margin + 5, bx + 4, margin + 22], outline=LINE, fill=HEADER)
        draw.text((bx - 10, margin + 4), sym, fill=MUTED, font=font_sm)

    y = margin + title_h

    if design.is_details_form_transaction and design.ribbon:
        y = _draw_ribbon(
            img,
            draw,
            design.ribbon,
            x0=margin,
            y0=y,
            x1=width - margin,
            font=font,
            font_sm=font_sm,
            font_bold=font_bold,
            hits=hits,
        )
    else:
        # global toolbar (Journal: только «Файл» — не рисуем полосу, вкладки сразу под заголовком)
        tb = design.toolbar_buttons
        only_file = len(tb) == 1 and (tb[0].label or "").lower().startswith("файл")
        toolbar_h = 34
        if tb and not only_file:
            draw.rectangle([margin, y, width - margin, y + toolbar_h], fill=TOOLBAR_BG, outline=LINE)
            _draw_toolbar_buttons(
                img,
                draw,
                tb,
                x=margin + 8,
                y=y,
                font=font,
                font_bold=font_bold,
                right_limit=width - margin - 60,
                hits=hits,
            )
            draw.rectangle([width - margin - 50, y + 6, width - margin - 30, y + 26], outline=LINE, fill=HEADER)
            draw.text((width - margin - 44, y + 8), "?", fill=(0, 90, 180), font=font_bold)
            y += toolbar_h + 4
        else:
            toolbar_h = 34  # высота для tab strip ниже

    # filter (SimpleList journal style)
    if design.filter_label:
        filter_h = 26
        draw.text((margin + 12, y + 4), design.filter_label, fill=TEXT, font=font)
        lw, _ = _text_size(draw, design.filter_label, font)
        cx0 = margin + 12 + lw + 8
        cx1 = cx0 + 140
        draw.rectangle([cx0, y + 1, cx1, y + 22], fill=WHITE, outline=LINE_DARK)
        draw.text((cx0 + 6, y + 4), design.filter_value, fill=TEXT, font=font)
        draw.polygon([(cx1 - 14, y + 8), (cx1 - 6, y + 8), (cx1 - 10, y + 14)], fill=MUTED)
        y += filter_h + 2

    content_top = y
    content_bottom = height - margin - 40

    if design.is_details_form_transaction:
        draw.rectangle([margin + 8, content_top, width - margin - 8, content_bottom], fill=WHITE, outline=LINE)
        _draw_dft(
            img,
            draw,
            design,
            left=margin + 8,
            right=width - margin - 8,
            top=content_top,
            bottom=content_bottom,
            font=font,
            font_bold=font_bold,
            font_sm=font_sm,
            hits=hits,
        )
    elif design.is_table_of_contents:
        nav_w = 210
        nav_left = margin + 8
        nav_right = nav_left + nav_w
        body_left = nav_right + 6
        body_right = width - margin - 8
        _draw_toc_nav(
            draw,
            design,
            left=nav_left,
            right=nav_right,
            top=content_top,
            bottom=content_bottom,
            font=font,
            font_bold=font_bold,
            hits=hits,
        )
        if tab:
            _draw_toc_page(
                draw,
                design,
                tab,
                left=body_left,
                right=body_right,
                top=content_top,
                bottom=content_bottom,
                font=font,
                font_bold=font_bold,
                font_sm=font_sm,
                hits=hits,
            )
    else:
        # tabs (не для SimpleListDetails — там FastTabs внутри details)
        if not design.is_simple_list_details:
            tabs = design.tabs
            tab_h = 24
            tab_tb = design.tab_toolbar
            # Journal Strip: вкладки (рамка у активной) ≠ меню (flat + ▾)
            journal_tabs = bool(tab_tb) and not design.is_simple_list
            if tabs:
                # фон полосы вкладок
                if journal_tabs:
                    draw.rectangle(
                        [margin, y, width - margin, y + tab_h + 2],
                        fill=(220, 230, 240),
                        outline=LINE,
                    )
                tx = margin + 10
                for i, tab_name in enumerate(tabs):
                    tw, _ = _text_size(draw, tab_name, font)
                    tw += 24
                    active = i == design.active_tab
                    box = (tx, y, tx + tw, y + tab_h)
                    if journal_tabs:
                        if active:
                            draw.rectangle([*box], fill=WHITE, outline=LINE)
                            draw.line([tx + 1, y + tab_h, tx + tw - 1, y + tab_h], fill=WHITE, width=2)
                        # inactive — только текст, без рамки
                    else:
                        fill = TAB_ACTIVE if active else TAB_IDLE
                        draw.rectangle([*box], fill=fill, outline=LINE)
                        if active:
                            draw.line([tx + 1, y + tab_h, tx + tw - 1, y + tab_h], fill=WHITE, width=2)
                    draw.text((tx + 10, y + 4), tab_name, fill=TEXT, font=font_bold if active else font)
                    hits.append(HitTarget(kind="tab", key=tab_name, label=tab_name, box=box))
                    tx += tw + 2
                y += tab_h

            strip_laid: list[tuple[ToolbarButton, tuple[int, int, int, int]]] = []
            if tab_tb and not design.is_simple_list:
                prefer_menu = (design.open_menu or "").strip()
                if not prefer_menu:
                    for q in annotate or []:
                        if q.kind == "menu" and q.needle:
                            prefer_menu = q.needle
                            break
                draw.rectangle([margin, y, width - margin, y + toolbar_h], fill=TOOLBAR_BG, outline=LINE)
                strip_laid = _draw_toolbar_buttons(
                    img,
                    draw,
                    tab_tb,
                    x=margin + 8,
                    y=y,
                    font=font,
                    font_bold=font_bold,
                    right_limit=width - margin - 20,
                    hits=hits,
                    flat=journal_tabs,
                    prefer=prefer_menu or None,
                )
                y += toolbar_h

            # открытое меню strip (поверх грида — рисуем после content)
            design.profile["_strip_laid"] = strip_laid

        content_top = y
        content_bottom = height - margin - 40
        draw.rectangle([margin + 8, content_top, width - margin - 8, content_bottom], fill=WHITE, outline=LINE)

        if design.is_simple_list_details:
            _draw_sld(
                draw,
                design,
                left=margin + 8,
                right=width - margin - 8,
                top=content_top,
                bottom=content_bottom,
                font=font,
                font_bold=font_bold,
                font_sm=font_sm,
                hits=hits,
            )
        elif tab and tab.kind == "details":
            _draw_details(
                draw,
                tab,
                left=margin + 8,
                right=width - margin - 8,
                top=content_top,
                bottom=content_bottom,
                font=font,
                font_bold=font_bold,
                font_sm=font_sm,
                hits=hits,
            )
        elif tab and tab.kind == "toc":
            _draw_toc(
                draw,
                design,
                tab,
                left=margin + 8,
                right=width - margin - 8,
                top=content_top,
                bottom=content_bottom,
                font=font,
                font_bold=font_bold,
                font_sm=font_sm,
                hits=hits,
            )
        else:
            _draw_grid(
                draw,
                design,
                grid_left=margin + 10,
                grid_right=width - margin - 22,
                grid_top=content_top + 4,
                content_bottom=content_bottom,
                font_sm=font_sm,
                hits=hits,
            )

    by = height - margin - 34
    draw.rectangle([margin, by, width - margin, height - margin], fill=BG, outline=LINE)
    status = design.status_text
    if tab and tab.kind == "toc" and tab.help_text and not status:
        status = tab.help_text
    if status:
        draw.text((margin + 12, by + 10), _fit_text(draw, status, font_sm, width - 140), fill=MUTED, font=font_sm)
    _draw_button(draw, (width - margin - 100, by + 5, width - margin - 12, by + 28), "Закрыть", font)

    # --menu / --point menu=: открыть dropdown под кнопкой strip
    open_key = (design.open_menu or "").strip()
    if not open_key:
        for q in annotate or []:
            if q.kind == "menu" and q.needle:
                open_key = q.needle
                break
    strip_laid = design.profile.pop("_strip_laid", None) or []
    if open_key and strip_laid:
        anchor_btn: ToolbarButton | None = None
        anchor_box: tuple[int, int, int, int] | None = None
        # 1) кнопка-якорь по подписи
        for btn, box in strip_laid:
            if _norm_menu(btn.label) == _norm_menu(open_key) or _norm_menu(open_key) in _norm_menu(btn.label):
                anchor_btn, anchor_box = btn, box
                break
        # 2) пункт внутри submenu → открыть родителя, подсветить пункт
        popup_hl: str | None = None
        if anchor_btn is None:
            for btn, box in strip_laid:
                for it in btn.menu_items:
                    if _norm_menu(it) == _norm_menu(open_key) or _norm_menu(open_key) in _norm_menu(it):
                        anchor_btn, anchor_box = btn, box
                        popup_hl = it
                        break
                if anchor_btn is not None:
                    break
        if anchor_btn is not None and anchor_box is not None and anchor_btn.menu_items:
            _draw_menu_popup(
                draw,
                anchor_btn.menu_items,
                anchor=anchor_box,
                font=font,
                hits=hits,
                highlight=popup_hl,
            )
            design.profile["_open_menu"] = anchor_btn.label
            if popup_hl:
                design.profile["_open_menu_item"] = popup_hl

    # выделение --point: только рамка
    matched: list[str] = []
    for q in annotate or []:
        hit = match_hit(hits, q)
        if hit:
            draw_highlight(draw, hit)
            matched.append(f"{q.needle}→{hit.kind}:{hit.label}")
        else:
            matched.append(f"{q.needle}→NOT_FOUND")
    if annotate:
        design.profile["_annotate_result"] = matched

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.suffix.lower() in {".jpg", ".jpeg"}:
        img.save(out_path, format="JPEG", quality=92, optimize=True)
    else:
        img.save(out_path)
    return out_path
