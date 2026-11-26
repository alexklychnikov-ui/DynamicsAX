from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .annotate import (
    apply_dft_view,
    find_field_on_line_tabs,
    find_field_on_tabs,
    parse_annotate_arg,
    pin_annotate_targets,
    resolve_field_datasource,
    resolve_tab_for_query,
    datasource_dft_view,
)
from .form_design import FormDesign, load_form_design, resolve_active_tab
from .render_ax import render_form_jpeg
from .sample_data import ROW_COUNT

ROOT = Path(__file__).resolve().parent
DEFAULT_OUT = ROOT / "out"
DEFAULT_PROFILES = ROOT / "profiles"
DEFAULT_XPO_DIR = ROOT.parent / "XPO"


def generate_form_image(
    form_name: str,
    *,
    xpo_path: Path | None = None,
    xpo_dir: Path = DEFAULT_XPO_DIR,
    out_dir: Path = DEFAULT_OUT,
    profiles_dir: Path = DEFAULT_PROFILES,
    fmt: str = "jpg",
    row_count: int = ROW_COUNT,
    active_tab: int | str | None = None,
    point: list[str] | None = None,
    menu: str | None = None,
) -> tuple[Path, FormDesign]:
    """
    Вход: имя формы.
    point: цели для красного обрамления («Тип площади», field=AreaType, tab=Обзор, menu=Создать).
    menu: открыть dropdown strip/ribbon (MENUBUTTON) или подсветить пункт (leaf).
    Если цель на другой вкладке — вкладка переключается автоматически (если --tab не задан).
    """
    point_args = list(point or [])
    if menu and str(menu).strip():
        m = str(menu).strip()
        # рамка на якорь/пункт + open_menu для popup
        if not any(str(p).lower().startswith("menu=") for p in point_args):
            point_args.append(f"menu={m}")
    queries = [parse_annotate_arg(p) for p in point_args if p and str(p).strip()]

    design, _used_xpo = load_form_design(
        form_name,
        xpo_path=xpo_path,
        xpo_dir=xpo_dir,
        profiles_dir=profiles_dir,
        row_count=row_count,
        active_tab=active_tab,
    )
    if menu and str(menu).strip():
        design.open_menu = str(menu).strip()

    # поля за лимитом 8 колонок — запинить в grid; авто-вкладка + DFT Заголовок/Строки
    if queries:
        pinned = pin_annotate_targets(design, queries, row_count=row_count)
        if active_tab is None:
            tab_ref = pinned
            if tab_ref is None:
                for q in queries:
                    tab_ref = resolve_tab_for_query(design, q)
                    if tab_ref is not None:
                        break
            if tab_ref is not None:
                design._active_tab = resolve_active_tab(
                    design.tab_models, tab_ref, design.profile, style=design.style
                )

        # DFT: ...Table → Заголовок, ...Line → Строки (+ вкладка деталей строки)
        if (design.style or "").lower() == "detailsformtransaction":
            for q in queries:
                if q.kind not in {None, "field"}:
                    continue
                ds = resolve_field_datasource(design, q.needle)
                line_found = find_field_on_line_tabs(design, q)
                head_found = find_field_on_tabs(design, q)
                if not ds and line_found:
                    _li, fld = line_found
                    ds = resolve_field_datasource(design, fld.name) or "PurchLine"
                if not ds and head_found:
                    _hi, fld = head_found
                    ds = resolve_field_datasource(design, fld.name)
                if ds:
                    view = datasource_dft_view(ds)
                    # Line_* поля без ...Line в имени DS (PurchLine_W) — уже lines
                    if line_found and (view == "lines" or ds.lower().endswith("_w")):
                        view = "lines"
                    apply_dft_view(design, view)
                    design.profile["_dft_view_auto"] = design.dft_view
                    design.profile["_dft_view_ds"] = ds
                    if view == "lines" and line_found:
                        design._active_line_tab = line_found[0]
                        design.profile["_line_tab"] = design.line_tab_models[line_found[0]].caption
                    break

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{form_name}_{stamp}.{fmt.lstrip('.')}"
    out_path = out_dir / filename
    render_form_jpeg(design, out_path, annotate=queries or None)
    return out_path, design
