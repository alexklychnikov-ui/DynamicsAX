from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from .form_design import FormDesign


@dataclass
class HitTarget:
    """Прямоугольник UI-элемента на JPEG (для выделения)."""

    kind: str  # field | tab | menu | fasttab | nested_tab
    key: str  # AOT name / caption
    label: str
    box: tuple[int, int, int, int]  # x0,y0,x1,y1
    meta: dict = field(default_factory=dict)

    @property
    def center(self) -> tuple[int, int]:
        x0, y0, x1, y1 = self.box
        return (x0 + x1) // 2, (y0 + y1) // 2

    @property
    def tip(self) -> tuple[int, int]:
        """Якорная точка цели — верхняя середина box."""
        x0, y0, x1, _y1 = self.box
        return (x0 + x1) // 2, y0 + 2


@dataclass
class AnnotateQuery:
    raw: str
    kind: str | None = None  # field|tab|menu|fasttab|auto
    value: str = ""

    @property
    def needle(self) -> str:
        return (self.value or self.raw).strip()


def parse_annotate_arg(text: str) -> AnnotateQuery:
    """
    Примеры:
      --point "Тип площади"
      --point field=AreaType
      --point tab=Параметры
      --point menu=Создать
      --point fasttab=Подключение
    """
    text = (text or "").strip()
    m = re.match(r"^(field|tab|menu|fasttab|nested_tab)\s*=\s*(.+)$", text, re.I)
    if m:
        return AnnotateQuery(raw=text, kind=m.group(1).lower(), value=m.group(2).strip().strip("\"'"))
    return AnnotateQuery(raw=text, kind=None, value=text)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _match_score(needle: str, *candidates: str) -> int:
    n = _norm(needle)
    if not n:
        return 0
    best = 0
    for c in candidates:
        c_n = _norm(c)
        if not c_n:
            continue
        if c_n == n:
            best = max(best, 100)
        elif n in c_n or c_n in n:
            best = max(best, 80)
        elif c_n.replace(" ", "") == n.replace(" ", ""):
            best = max(best, 90)
    return best


def match_hit(hits: Iterable[HitTarget], query: AnnotateQuery) -> HitTarget | None:
    kind = query.kind
    needle = query.needle
    best: HitTarget | None = None
    best_score = 0
    for h in hits:
        if kind and h.kind != kind and not (kind == "field" and h.kind == "field"):
            if kind == "tab" and h.kind in {"tab", "fasttab", "nested_tab"}:
                pass
            elif kind == "menu" and h.kind == "menu":
                pass
            elif kind == "fasttab" and h.kind == "fasttab":
                pass
            elif kind == "field" and h.kind == "field":
                pass
            else:
                continue
        score = _match_score(needle, h.key, h.label, h.meta.get("name", ""), h.meta.get("title", ""))
        if kind is None:
            # auto: чуть приоритетнее field
            if h.kind == "field":
                score += 2
            elif h.kind in {"tab", "fasttab"}:
                score += 1
        if score > best_score:
            best_score = score
            best = h
    return best if best_score >= 70 else None


def _iter_tab_field_pool(design: FormDesign, tab_idx: int):
    """Видимые + полные поля таблицы/DataGroup вкладки (даже если grid обрезан до 8)."""
    from .table_meta import default_catalog

    tm = design.tab_models[tab_idx]
    ds_map = {d.name: (d.table or d.name) for d in design.datasources}
    catalog = default_catalog()
    seen: set[str] = set()

    for g in tm.left_groups + tm.right_groups + [x for col in tm.col_groups for x in col]:
        for f in g.fields:
            if f.name not in seen:
                seen.add(f.name)
                yield f
    if not tm.grid:
        return
    for f in tm.grid.fields:
        if f.name not in seen:
            seen.add(f.name)
            yield f
    table = catalog.get(ds_map.get(tm.grid.data_source, tm.grid.data_source) or "")
    if not table:
        return
    if tm.grid.data_group:
        for f in table.group_fields(tm.grid.data_group):
            if f.name not in seen:
                seen.add(f.name)
                yield f
    # не сыпать всю таблицу: иначе поле с details-вкладки «находится» на Обзоре


def _iter_line_tab_fields(design: FormDesign, tab_idx: int):
    if tab_idx < 0 or tab_idx >= len(design.line_tab_models):
        return
    tm = design.line_tab_models[tab_idx]
    seen: set[str] = set()
    for g in tm.left_groups + tm.right_groups + [x for col in tm.col_groups for x in col]:
        for f in g.fields:
            if f.name not in seen:
                seen.add(f.name)
                yield f


def find_field_on_line_tabs(design: FormDesign, query: AnnotateQuery) -> tuple[int, object] | None:
    """Поле на LineDetailsTab (детали строки)."""
    if query.kind in {"tab", "menu", "fasttab", "nested_tab"}:
        return None
    needle = query.needle
    best: tuple[int, int, object] | None = None
    for i, _tm in enumerate(design.line_tab_models):
        for f in _iter_line_tab_fields(design, i):
            score = _match_score(needle, f.name, f.title)
            if score < 80:
                continue
            cand = (score, i, f)
            if best is None or cand[0] > best[0]:
                best = cand
    if not best:
        return None
    return best[1], best[2]


def find_field_on_tabs(design: FormDesign, query: AnnotateQuery) -> tuple[int, object] | None:
    """Вернуть (tab_index, TableField) лучшего совпадения по вкладкам заголовка."""
    if query.kind in {"tab", "menu", "fasttab", "nested_tab"}:
        return None
    needle = query.needle
    # score, prefer_details, tab_idx, field — при равном score details (видимая группа) важнее grid
    best: tuple[int, int, int, object] | None = None
    for i, tm in enumerate(design.tab_models):
        for f in _iter_tab_field_pool(design, i):
            score = _match_score(needle, f.name, f.title)
            if score < 80:
                continue
            prefer = 1 if tm.kind == "details" else 0
            # поле явно в группе вкладки — ещё выше
            if any(f.name in {x.name for x in g.fields} for g in tm.left_groups + tm.right_groups):
                prefer = 2
            cand = (score, prefer, i, f)
            if best is None or cand[:2] > best[:2]:
                best = cand
    if not best:
        return None
    return best[2], best[3]


def datasource_dft_view(data_source: str) -> str:
    """...Table → header (Заголовок); ...Line → lines (Строки)."""
    n = (data_source or "").strip()
    low = n.lower()
    if low.endswith("line") or "line" in low:
        return "lines"
    if low.endswith("table"):
        return "header"
    return "header"


def resolve_field_datasource(design: FormDesign, field_name: str) -> str | None:
    """DataSource контрола с DataField=field (Table предпочтительнее Line при неоднозначности)."""
    needle = (field_name or "").strip()
    if not needle:
        return None
    table_ds: str | None = None
    line_ds: str | None = None
    for c in design.controls:
        if (c.data_field or "") != needle:
            continue
        ds = (c.data_source or "").strip()
        if not ds:
            continue
        view = datasource_dft_view(ds)
        if view == "header" and not table_ds:
            table_ds = ds
        elif view == "lines" and not line_ds:
            line_ds = ds
    return table_ds or line_ds


def apply_dft_view(design: FormDesign, view: str) -> None:
    """Переключить DFT Заголовок/Строки + подсветку кнопок Показать."""
    if view not in {"header", "lines"}:
        return
    design.dft_view = view
    if not design.ribbon:
        return
    for g in design.ribbon.groups:
        for b in g.buttons:
            lab = (b.label or "").lower()
            if lab.startswith("заголов"):
                b.toggled = view == "header"
            elif lab.startswith("строк"):
                b.toggled = view == "lines"


def pin_annotate_targets(design: FormDesign, queries: list[AnnotateQuery], *, row_count: int = 3) -> int | None:
    """
    Если --point на поле вне первых 8 колонок — вставить его в видимый grid
    и вернуть индекс вкладки для авто-переключения.
    """
    from .sample_data import sample_rows

    pinned_tab: int | None = None
    for q in queries:
        found = find_field_on_tabs(design, q)
        if not found:
            continue
        tab_idx, field = found
        tm = design.tab_models[tab_idx]
        if not tm.grid:
            if pinned_tab is None:
                pinned_tab = tab_idx
            continue
        grid = tm.grid
        if any(f.name == field.name for f in grid.fields):
            if pinned_tab is None:
                pinned_tab = tab_idx
            continue
        # оставить контекст (первые колонки) + цель
        keep = [f for f in grid.fields if f.name != field.name][:6]
        keep.append(field)
        grid.fields = keep[:8]
        grid.rows = sample_rows(grid.fields, row_count)
        if pinned_tab is None:
            pinned_tab = tab_idx
    return pinned_tab


def resolve_tab_for_query(design: FormDesign, query: AnnotateQuery) -> int | str | None:
    """
    Если цель на другой вкладке — вернуть caption/index вкладки для active_tab.
    Для SimpleListDetails FastTabs контент рисуется стопкой — вкладку не переключаем.
    """
    if design.is_simple_list_details:
        return None
    needle = query.needle
    kind = query.kind

    if kind in {"tab", "fasttab"} or (kind is None and any(_match_score(needle, t) >= 80 for t in design.tabs)):
        for i, t in enumerate(design.tabs):
            if _match_score(needle, t) >= 80:
                return i
        for i, tm in enumerate(design.tab_models):
            if _match_score(needle, tm.name, tm.caption) >= 80:
                return i

    found = find_field_on_tabs(design, query)
    if found:
        return found[0]

    # details groups (уже в pool, но на всякий)
    for i, tm in enumerate(design.tab_models):
        names: list[str] = []
        for g in tm.left_groups + tm.right_groups:
            names.extend([g.title, g.name])
            for f in g.fields:
                names.extend([f.name, f.title])
        if names and _match_score(needle, *names) >= 80:
            return i
    return None


def draw_highlight(
    draw,
    target: HitTarget,
    *,
    color: tuple[int, int, int] = (220, 0, 0),
    width: int = 3,
) -> None:
    """Красная прямоугольная обводка цели (--point), без стрелки."""
    x0, y0, x1, y1 = target.box
    draw.rectangle([x0 - 2, y0 - 2, x1 + 2, y1 + 2], outline=color, width=width)
