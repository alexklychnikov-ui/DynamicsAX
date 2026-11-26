from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .aot_catalog import default_aot
from .labels import label_store
from .sample_data import ROW_COUNT, sample_rows
from .table_meta import TableCatalog, TableField, default_catalog


@dataclass
class ToolbarButton:
    label: str
    image_id: int | None = None
    toggled: bool = False
    big: bool = True  # False = compact: 16px слева + текст (как «Копирование»)
    has_submenu: bool = False  # MENUBUTTON → ▾ справа
    menu_items: list[str] = field(default_factory=list)  # пункты выпадающего меню


@dataclass
class RibbonGroup:
    caption: str
    buttons: list[ToolbarButton] = field(default_factory=list)
    links: list[str] = field(default_factory=list)  # мелкие текстовые команды над иконками


@dataclass
class RibbonModel:
    tabs: list[str] = field(default_factory=list)
    active_tab: int = 0
    groups: list[RibbonGroup] = field(default_factory=list)


@dataclass
class FormControl:
    kind: str
    name: str = ""
    parent: str = ""
    caption: str = ""
    text: str = ""
    data_source: str = ""
    data_field: str = ""
    data_group: str = ""
    data_method: str = ""
    reference_field: str = ""
    menu_item: str = ""
    command: str = ""
    style: str = ""
    enum_type: str = ""
    help_text: str = ""
    normal_image: str = ""
    image_location: str = ""
    button_display: str = ""
    big: bool = False
    toggle_value: str = ""
    element_position: int = 10**18
    columns: int = 0


@dataclass
class FormDataSource:
    name: str
    table: str = ""


@dataclass
class GridModel:
    name: str
    data_source: str
    data_group: str = ""
    fields: list[TableField] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)


@dataclass
class DetailGroup:
    name: str
    title: str
    fields: list[TableField] = field(default_factory=list)
    values: list[str] = field(default_factory=list)


@dataclass
class TabModel:
    name: str
    caption: str
    kind: str = "empty"  # grid | details | toc | empty
    toolbar: list = field(default_factory=list)  # str | ToolbarButton
    grid: GridModel | None = None
    left_groups: list[DetailGroup] = field(default_factory=list)
    right_groups: list[DetailGroup] = field(default_factory=list)
    # DetailsFormTransaction FastTab: колонки групп (Left/Mid/Right)
    col_groups: list[list[DetailGroup]] = field(default_factory=list)
    header_text: str = ""
    help_text: str = ""


@dataclass
class FastTabModel:
    name: str
    caption: str
    groups: list[DetailGroup] = field(default_factory=list)
    # явные поля на странице (не в DataGroup) — ConnectionString и т.п.
    extra_fields: list[TableField] = field(default_factory=list)
    extra_values: list[str] = field(default_factory=list)
    nested_tabs: list[str] = field(default_factory=list)
    nested_active: int = 0
    nested_toolbar: list[str] = field(default_factory=list)
    nested_grid: GridModel | None = None


@dataclass
class SimpleListDetailsModel:
    list_grid: GridModel | None = None
    header_fields: list[TableField] = field(default_factory=list)
    header_values: list[str] = field(default_factory=list)
    fast_tabs: list[FastTabModel] = field(default_factory=list)


_EXTCODE_FIELDS = [
    TableField(name="ExtCodeId", label="Код", ax_type="STRING"),
    TableField(name="ExtCodeValue", label="Внешний код", ax_type="STRING"),
    TableField(name="Description", label="Описание", ax_type="STRING"),
]

_NUMSEQ_FIELDS = [
    TableField(name="referenceLabel", label="Ссылка", ax_type="STRING"),
    TableField(name="NumberSequenceId", label="Код номерной серии", ax_type="STRING"),
]


_COMMAND_LABELS = {
    "260": "Создать",
    "2832": "Удалить",
}

_MENU_FALLBACK = {
    "NumberSequenceGroupPurch": "Группа номерных серий",
    "PlNumberSequenceGroupInvent": "Группа номерных серий (склад)",
    "OdbcAdmin_RU": "Настройка ODBC",
    "RetailAddItemMenuItem": "Добавить продукты",
    "RetailAddItems": "Добавить продукты",
    "PurchTotals": "Итоги",
    "Totals": "Итоги",
    "PurchCopyAllHeader": "Из всех",
    "PurchCopyJournalHeader": "Из журнала",
    "LedgerTransVoucher": "Ваучер",
    "LedgerTransVoucher1": "Ваучер",
    "CustInvoiceJournalTotals": "Итоги",
    "CustInvoiceJourTotals": "Итоги",
    "SubLedgerJournal": "Журнал субконто",
    "SubLedgerJournalLine_Overview": "Журнал субконто",
    "MarkupTrans_HeadingSales": "Расходы",
    "CustTrans": "Проводки",
    "TaxTrans": "Разнесенные налоги",
    "CommissionTrans": "Комиссия",
    "SalesShippingStat": "Отгрузки",
    "CustPackingSlipJournal": "Отборочная накладная",
    "InterCompanyTransferInventDim": "Внутрихолдинговый",
    "SourceDocumentLineAccountingDistributionEntry": "Просмотр распределений",
}

_JOURNAL_LINE_ORDER = (
    "ItemId",
    "Name",
    "Qty",
    "SalesPrice",
    "LineAmount",
    "LineAmountTax",
    "DiscPercent",
    "DiscAmount",
    "TaxGroup",
    "TaxItemGroup",
)

# SYS MenuItem.NormalImage (нет в CUS AOT) — на кнопке формы NI пустой
_MENU_IMAGE_FALLBACK = {
    "PurchCopyJournalHeader": 12403,
    # All: в выгрузке отдельно не пришёл — тот же NI что Journal (уточнить при необходимости)
    "PurchCopyAllHeader": 12403,
}

_OVERVIEW_FIELD_ORDER = (
    "ProfileId",
    "Description",
    "IntegrationType",
    "Active",
    "Name",
    "NameId",
)

# CustInvoiceJour / journal OverviewGrid (как на скрине Обзор)
_JOURNAL_OVERVIEW_ORDER = (
    "InvoiceAccount",
    "SalesId",
    "InvoiceDate",
    "InvoiceId",
    "CreatedDateTime",
    "LedgerVoucher",
    "OrderAccount",
    "Name",
    "InvoicingName",
    "CurrencyCode",
    "InvoiceAmount",
    "InvoicePostingType_RU",
)

_NESTED_EXPORT_FIELD_ORDER = (
    "TransType",
    "ExpTableName",
    "ExportActive",
    "ExportMode",
    "ClearExtData",
    "SelectionMode",
)

_PURCH_LINE_GRID_ORDER = (
    "LineNumber",
    "ItemId",
    "Name",
    "ProcurementCategory",
    "VariantId",
    "InventLocationId",
    "PurchQty",
    "PurchUnit",
    "PurchPrice",
    "LineAmount",
)

_FIELD_CTRL_KINDS = {
    "STRINGEDIT",
    "COMBOBOX",
    "INTEDIT",
    "INT64EDIT",
    "REALEDIT",
    "CHECKBOX",
    "DATEEDIT",
    "TIMEEDIT",
    "REFERENCEGROUP",
}


@dataclass
class FormDesign:
    form_name: str
    caption: str = ""
    style: str = ""
    data_source: str = ""
    controls: list[FormControl] = field(default_factory=list)
    datasources: list[FormDataSource] = field(default_factory=list)
    grids: list[GridModel] = field(default_factory=list)
    tab_models: list[TabModel] = field(default_factory=list)
    sld: SimpleListDetailsModel | None = None
    ribbon: RibbonModel | None = None
    dft_view: str = "lines"  # lines | header — как Показать на DFT
    line_toolbar: list[ToolbarButton] = field(default_factory=list)
    line_grid: GridModel | None = None
    line_tab_models: list[TabModel] = field(default_factory=list)
    profile: dict[str, Any] = field(default_factory=dict)
    open_menu: str | None = None  # подпись strip/ribbon → открыть dropdown
    _active_tab: int = 0
    _active_line_tab: int = 0

    @property
    def active_line_tab_model(self) -> TabModel | None:
        if not self.line_tab_models:
            return None
        i = max(0, min(self._active_line_tab, len(self.line_tab_models) - 1))
        return self.line_tab_models[i]

    @property
    def is_simple_list(self) -> bool:
        return (self.style or "").lower() == "simplelist"

    @property
    def is_simple_list_details(self) -> bool:
        return (self.style or "").lower() == "simplelistdetails"

    @property
    def is_table_of_contents(self) -> bool:
        return (self.style or "").lower() == "tableofcontents"

    @property
    def is_details_form_transaction(self) -> bool:
        return (self.style or "").lower() == "detailsformtransaction"

    @property
    def primary_grid(self) -> GridModel | None:
        if self.is_simple_list_details and self.sld and self.sld.list_grid:
            return self.sld.list_grid
        tab = self.active_tab_model
        if tab is not None:
            # для details/empty не подмешивать grid другой вкладки в title/columns
            return tab.grid
        return self.grids[0] if self.grids else None

    @property
    def active_tab_model(self) -> TabModel | None:
        if not self.tab_models:
            return None
        i = max(0, min(self._active_tab, len(self.tab_models) - 1))
        return self.tab_models[i]

    @property
    def toolbar_buttons(self) -> list[ToolbarButton]:
        """Глобальный ActionPane / ribbon: подписи + NormalImage id."""
        if self.profile.get("toolbar_buttons"):
            out: list[ToolbarButton] = []
            for item in self.profile["toolbar_buttons"]:
                if isinstance(item, dict):
                    out.append(
                        ToolbarButton(
                            str(item.get("label") or item.get("text") or ""),
                            _parse_image_id(str(item.get("image_id") or item.get("NormalImage") or "")),
                        )
                    )
                else:
                    out.append(ToolbarButton(str(item)))
            return [b for b in out if b.label]
        if self.is_simple_list_details:
            return _global_toolbar(self.controls)
        if self.is_details_form_transaction:
            # вкладки ribbon (Файл + ActionPaneTab); крупные кнопки — в design.ribbon
            tabs = [ToolbarButton("Файл")]
            if self.ribbon and self.ribbon.tabs:
                for t in self.ribbon.tabs:
                    tabs.append(ToolbarButton(t))
            return tabs[:10] or [ToolbarButton("Файл")]
        if not self.is_simple_list and self.tab_models:
            return [ToolbarButton("Файл")]
        labels: list[ToolbarButton] = [
            ToolbarButton("Файл"),
            ToolbarButton("Создать"),
            ToolbarButton("Удалить"),
        ]
        for ctrl in self.controls:
            if ctrl.kind != "MENUITEMBUTTON":
                continue
            if ctrl.parent and ("Input" in ctrl.parent or "Output" in ctrl.parent):
                continue
            lab = _button_label(ctrl)
            if lab and all(b.label != lab for b in labels):
                labels.append(ToolbarButton(lab, _parse_image_id(ctrl.normal_image)))
        return labels

    @property
    def tabs(self) -> list[str]:
        if self.profile.get("tabs"):
            return list(self.profile["tabs"])
        if self.is_simple_list_details and self.sld:
            return [t.caption for t in self.sld.fast_tabs]
        if self.tab_models:
            return [t.caption for t in self.tab_models]
        return [c.caption or c.name for c in self.controls if c.kind == "TABPAGE"]

    @property
    def tab_toolbar(self) -> list[str]:
        tab = self.active_tab_model
        return list(tab.toolbar) if tab else []

    @property
    def has_open_posted_filter(self) -> bool:
        return any(c.name == "AllOpenPosted" or c.enum_type == "AllOpenPosted" for c in self.controls)

    @property
    def filter_label(self) -> str:
        if self.profile.get("filter_label"):
            return str(self.profile["filter_label"])
        return "Показать:" if self.has_open_posted_filter else ""

    @property
    def filter_value(self) -> str:
        if self.profile.get("filter_value"):
            return str(self.profile["filter_value"])
        if self.has_open_posted_filter:
            em = default_aot().get_enum("AllOpenPosted")
            if em and em.values:
                for v in em.values:
                    if v.name.lower() == "open":
                        return v.title
                return em.values[min(1, len(em.values) - 1)].title
        return ""

    @property
    def grid_columns(self) -> list[str]:
        if self.profile.get("grid_columns"):
            return list(self.profile["grid_columns"])
        g = self.primary_grid
        if not g or not g.fields:
            return ["(нет колонок)"]
        return [f.title for f in g.fields]

    @property
    def sample_rows(self) -> list[list[str]]:
        if self.profile.get("sample_rows"):
            return [list(r) for r in self.profile["sample_rows"]]
        g = self.primary_grid
        return list(g.rows) if g else []

    @property
    def title(self) -> str:
        if self.profile.get("window_title"):
            return str(self.profile["window_title"])
        cap = self.profile.get("caption_text") or _humanize_label(self.caption, self.form_name) or self.form_name
        if isinstance(cap, str) and cap.startswith("@"):
            cap = self.form_name
        g = self.primary_grid
        suffix = ""
        if self.is_details_form_transaction:
            # как на живой форме: Заказ на покупку: POxxxx, …
            purch = None
            for tm in self.tab_models:
                for grp in tm.left_groups + tm.right_groups + [g for col in tm.col_groups for g in col]:
                    for f, v in zip(grp.fields, grp.values):
                        if f.name.lower() == "purchid" and v:
                            purch = v
                            break
                    if purch:
                        break
                if purch:
                    break
            if not purch:
                purch = "PO10900429"
            suffix = f" - Заказ на покупку: {purch}, ООО ПЕРСПЕКТИВА"
        elif g and g.rows and g.fields:
            row0 = {f.name: v for f, v in zip(g.fields, g.rows[0])}
            # Journal: Накладная: xxx, CST-…
            inv = row0.get("InvoiceId") or row0.get("InvoiceAccount")
            acct = row0.get("OrderAccount") or row0.get("InvoiceAccount")
            if inv and "InvoiceId" in row0:
                suffix = f" - Накладная: {inv}"
                if acct and acct != inv:
                    suffix += f", {acct}"
            else:
                parts = []
                for f, v in zip(g.fields, g.rows[0]):
                    nl = f.name.lower()
                    if nl in {"journalnum", "nameid", "areaid", "name", "channelid", "id"}:
                        parts.append(f"{f.title}: {v}")
                        break
                    if nl.endswith("num") and "sequence" not in nl and "number" not in nl:
                        parts.append(f"{f.title}: {v}")
                        break
                if parts:
                    suffix = " - " + ", ".join(parts)
        return f"{cap} (2 - slat){suffix}"

    @property
    def status_text(self) -> str:
        if self.profile.get("status_text"):
            return str(self.profile["status_text"])
        tab = self.active_tab_model
        if tab:
            children = _children_map(self.controls)
            for ctrl in _descendants(tab.name, children):
                if ctrl.help_text:
                    return _humanize_label(ctrl.help_text)
        for ctrl in self.controls:
            if ctrl.help_text:
                return _humanize_label(ctrl.help_text)
        return ""

    @property
    def active_tab(self) -> int:
        return self._active_tab

    @property
    def checkbox_column(self) -> bool:
        if "checkbox_column" in self.profile:
            return bool(self.profile["checkbox_column"])
        if self.is_simple_list_details:
            return False
        tab = self.active_tab_model
        if tab and tab.kind in {"details", "toc"}:
            return False
        return True


def _humanize_label(value: str, fallback: str = "") -> str:
    if not value:
        return fallback
    return label_store().resolve(value, fallback=fallback or value)


def _decode_xpo(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    for enc in ("utf-8", "cp1251"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("cp1251", errors="replace")


def _prop(block: str, key: str) -> str:
    # первая строка props часто без отступа; учёт \r\n из XPO
    m = re.search(rf"(?m)^[ \t]*{re.escape(key)}[ \t]+#?(.*?)\s*$", block.replace("\r\n", "\n"))
    return m.group(1).strip() if m else ""


def extract_form_block(xpo_text: str, form_name: str) -> str:
    m = re.search(rf"(?m)^  FORM #{re.escape(form_name)}\b", xpo_text)
    if not m:
        m = re.search(rf"FORM #{re.escape(form_name)}\b", xpo_text)
    if not m:
        raise ValueError(f"FORM #{form_name} не найден в XPO")
    start = m.start()
    nxt = re.search(r"(?m)^\*\*\*Element:|^  FORM #", xpo_text[start + 10 :])
    return xpo_text[start : start + 10 + nxt.start()] if nxt else xpo_text[start:]


def parse_datasources(form_block: str) -> list[FormDataSource]:
    out: list[FormDataSource] = []
    for m in re.finditer(
        r"(?ms)OBJECTPOOL\s+PROPERTIES\s+(.*?)^\s+ENDPROPERTIES",
        form_block,
    ):
        props = m.group(1)
        name = _prop(props, "Name")
        table = _prop(props, "Table") or name
        if name:
            out.append(FormDataSource(name=name, table=table))
    return out


def parse_design_controls(form_block: str) -> tuple[str, str, str, list[FormControl]]:
    dm = re.search(r"(?m)^  DESIGN\b", form_block)
    if not dm:
        return "", "", "", []
    em = re.search(r"(?m)^  ENDDESIGN\b", form_block[dm.start() :])
    design = form_block[dm.start() : dm.start() + em.end()] if em else form_block[dm.start() :]
    head = design.split("CONTAINER", 1)[0]
    caption = _humanize_label(_prop(head, "Caption"))
    style = _prop(head, "Style")
    data_source = _prop(head, "DataSource")

    controls: list[FormControl] = []
    for m in re.finditer(
        r"(?ms)^      CONTROL (\w+)\s+PROPERTIES\s+(.*?)^\s+ENDPROPERTIES",
        design,
    ):
        kind = m.group(1).upper()
        props = m.group(2)
        ep_raw = _prop(props, "ElementPosition")
        try:
            ep = int(ep_raw) if ep_raw else 10**18
        except ValueError:
            ep = 10**18
        cols_raw = _prop(props, "Columns")
        try:
            cols = int(cols_raw) if cols_raw and cols_raw.lower() != "auto" else 0
        except ValueError:
            cols = 0
        controls.append(
            FormControl(
                kind=kind,
                name=_prop(props, "Name"),
                parent=_prop(props, "HierarchyParent"),
                caption=_humanize_label(_prop(props, "Caption")),
                text=_humanize_label(_prop(props, "Text")),
                data_source=_prop(props, "DataSource"),
                data_field=_prop(props, "DataField"),
                data_group=_prop(props, "DataGroup"),
                data_method=_prop(props, "DataMethod"),
                reference_field=_prop(props, "ReferenceField"),
                menu_item=_prop(props, "MenuItemName"),
                command=_prop(props, "Command"),
                style=_prop(props, "Style"),
                enum_type=_prop(props, "EnumType"),
                help_text=_humanize_label(_prop(props, "HelpText")),
                normal_image=_prop(props, "NormalImage"),
                image_location=_prop(props, "ImageLocation"),
                button_display=_prop(props, "ButtonDisplay"),
                big=(_prop(props, "Big") or "").lower() in {"yes", "1", "true"},
                toggle_value=_prop(props, "ToggleValue"),
                element_position=ep,
                columns=cols,
            )
        )
    return caption, style, data_source, controls


def _parse_image_id(raw: str) -> int | None:
    s = (raw or "").strip().lstrip("#")
    if not s or not s.isdigit():
        return None
    v = int(s)
    return v or None


def _resolve_control_image(ctrl: FormControl) -> int | None:
    """NormalImage с кнопки формы, иначе с MenuItem (AOT / fallback)."""
    img = _parse_image_id(ctrl.normal_image)
    if img:
        return img
    if not ctrl.menu_item:
        return None
    mi = default_aot().get_menuitem(ctrl.menu_item)
    if mi and mi.image_id:
        return mi.image_id
    return _MENU_IMAGE_FALLBACK.get(ctrl.menu_item)


def _ribbon_is_big(ctrl: FormControl) -> bool:
    """Big=Yes побеждает; иначе Text&Image above → крупная; left → compact 16px."""
    if ctrl.big:
        return True
    bd = (ctrl.button_display or "").lower()
    if "left" in bd:
        return False
    if "above" in bd:
        return True
    return False


def _expects_ribbon_image(ctrl: FormControl) -> bool:
    """Есть/ожидается иконка: NI, ImageLocation, ButtonDisplay*Image, MenuItem NI."""
    if _parse_image_id(ctrl.normal_image):
        return True
    if (ctrl.image_location or "").strip():
        return True
    bd = (ctrl.button_display or "").lower()
    if "image" in bd:
        return True
    if ctrl.menu_item and _resolve_control_image(ctrl):
        return True
    return False


_BUTTON_NAME_LABELS = {
    "HeaderViewButton": "Заголовок",
    "LineViewButton": "Строка",
}

_RIBBON_SKIP_GROUPS = {"PurchOrderList"}
_RIBBON_SKIP_BUTTONS = {
    "EditDetailsButton",
    "buttonRequestChange",
    "SalesPurchLineTaxItemGroupUpdate",
    "VetisPurchNotDeliveredCancel",
    "IOIncomingHeader",
    "ReceivedMessages",
}


def _ds_table_map(datasources: list[FormDataSource]) -> dict[str, str]:
    return {ds.name: (ds.table or ds.name) for ds in datasources}


def _children_map(controls: list[FormControl]) -> dict[str, list[FormControl]]:
    out: dict[str, list[FormControl]] = {}
    for c in controls:
        out.setdefault(c.parent or "", []).append(c)
    for kids in out.values():
        kids.sort(key=lambda c: (c.element_position, c.name))
    return out


def _descendants(root: str, children: dict[str, list[FormControl]]) -> list[FormControl]:
    out: list[FormControl] = []
    stack = list(children.get(root, []))
    while stack:
        c = stack.pop(0)
        out.append(c)
        stack[0:0] = children.get(c.name, [])
    return out


def _button_label(ctrl: FormControl) -> str:
    if ctrl.name in _BUTTON_NAME_LABELS:
        return _BUTTON_NAME_LABELS[ctrl.name]
    if ctrl.text:
        return ctrl.text
    if ctrl.caption:
        return ctrl.caption
    if ctrl.command and ctrl.command in _COMMAND_LABELS:
        return _COMMAND_LABELS[ctrl.command]
    if ctrl.menu_item:
        mi = default_aot().get_menuitem(ctrl.menu_item)
        if mi and mi.title and mi.title != ctrl.menu_item:
            return mi.title
        if ctrl.menu_item in _MENU_FALLBACK:
            return _MENU_FALLBACK[ctrl.menu_item]
        if ctrl.menu_item == "Totals":
            return "Итоги"
        return ctrl.menu_item
    return ctrl.name


def _is_ribbon_extra(name: str) -> bool:
    n = name or ""
    return bool(re.search(r"_(IN|BR|MY|RU|JP|W|MX)$", n)) or n in _RIBBON_SKIP_BUTTONS


def _is_strip_locale_skip(name: str) -> bool:
    """Journal Strip: чужие локали прячем, _RU оставляем (Functions_RU и т.п.)."""
    n = name or ""
    if n in _RIBBON_SKIP_BUTTONS:
        return True
    return bool(re.search(r"_(IN|BR|MY|JP|W|MX|LT|HU|CN|FR|PL)$", n))


def build_ribbon(controls: list[FormControl]) -> RibbonModel:
    """ActionPaneHeader → вкладки + ButtonGroup крупных кнопок (как AX ribbon)."""
    children = _children_map(controls)
    tabs_ctrl = sorted(
        [c for c in controls if c.kind == "ACTIONPANETAB" and c.parent == "ActionPaneHeader"],
        key=lambda c: (c.element_position, c.name),
    )
    tab_labels: list[str] = []
    labeled_tabs: list[FormControl] = []
    for t in tabs_ctrl:
        lab = t.caption or t.name
        if not lab or lab.startswith("@"):
            continue
        if lab in tab_labels:
            continue
        tab_labels.append(lab)
        labeled_tabs.append(t)

    active = 0
    for i, t in enumerate(labeled_tabs):
        if t.name == "PurchOrder":
            active = i
            break
    active_ctrl = labeled_tabs[active] if labeled_tabs else None

    groups: list[RibbonGroup] = []
    if active_ctrl:
        for bg in children.get(active_ctrl.name, []):
            if bg.kind != "BUTTONGROUP":
                continue
            if bg.name in _RIBBON_SKIP_GROUPS:
                continue
            gcap = bg.caption or bg.name
            if not gcap or gcap.startswith("@"):
                gcap = bg.name
            btns: list[ToolbarButton] = []
            links: list[str] = []
            seen: set[str] = set()
            raw_btns = [
                c
                for c in children.get(bg.name, [])
                if c.kind in {"BUTTON", "COMMANDBUTTON", "MENUITEMBUTTON", "MENUBUTTON"}
            ]
            ordered = sorted(raw_btns, key=lambda c: (c.element_position, c.name))
            for ctrl in ordered:
                if _is_ribbon_extra(ctrl.name):
                    continue
                lab = _button_label(ctrl)
                if ctrl.name == "Totals" or ctrl.menu_item in {"Totals", "PurchTotals"}:
                    lab = "Итоги"
                if ctrl.menu_item in _MENU_FALLBACK and (not lab or lab == ctrl.menu_item or lab == ctrl.name):
                    lab = _MENU_FALLBACK[ctrl.menu_item]
                if not lab or lab.startswith("@") or lab in seen:
                    continue
                if bg.name == "PurchOrderView" and lab != "Итоги":
                    continue
                seen.add(lab)
                img_id = _resolve_control_image(ctrl)
                is_big = _ribbon_is_big(ctrl)
                # чистый текст без иконки (ВСД, Резервировать) → links сверху группы
                if not is_big and not img_id and not _expects_ribbon_image(ctrl):
                    if len(links) < 3:
                        links.append(lab)
                    continue
                toggled = (ctrl.toggle_value or "").lower() in {"on", "yes", "1"}
                if ctrl.name == "LineViewButton":
                    toggled = True
                if ctrl.name == "HeaderViewButton":
                    toggled = False
                n_big = sum(1 for b in btns if b.big)
                n_small = sum(1 for b in btns if not b.big)
                if is_big and n_big >= 4:
                    continue
                if not is_big and n_small >= 6:
                    continue
                btns.append(ToolbarButton(lab, img_id, toggled=toggled, big=is_big))
            if btns or links:
                groups.append(RibbonGroup(caption=gcap, buttons=btns, links=links))

    return RibbonModel(tabs=tab_labels or ["Заказ на покупку"], active_tab=active, groups=groups)


def build_line_toolbar(controls: list[FormControl]) -> list[ToolbarButton]:
    children = _children_map(controls)
    out: list[ToolbarButton] = []
    seen: set[str] = set()
    for strip in ("LineOverviewCoreActionButtonGroup", "LineOverviewActionButtonGroup"):
        for ctrl in children.get(strip, []):
            if ctrl.kind not in {"BUTTON", "COMMANDBUTTON", "MENUITEMBUTTON", "MENUBUTTON"}:
                continue
            lab = _button_label(ctrl)
            if not lab or lab.startswith("@") or lab in seen:
                continue
            if _is_ribbon_extra(ctrl.name):
                continue
            seen.add(lab)
            out.append(ToolbarButton(lab, _resolve_control_image(ctrl), big=False))
            if len(out) >= 12:
                return out
    return out


def pick_line_grid(grids: list[GridModel], controls: list[FormControl]) -> GridModel | None:
    by = {g.name: g for g in grids}
    if "LineSpec" in by:
        return by["LineSpec"]
    for c in controls:
        if c.kind == "GRID" and c.parent == "LineViewLines" and c.name in by:
            return by[c.name]
    return grids[0] if grids else None


def _ancestor_names(ctrl: FormControl, by_name: dict[str, FormControl]) -> list[str]:
    out: list[str] = []
    cur = ctrl
    seen: set[str] = set()
    while cur and cur.parent and cur.parent not in seen:
        seen.add(cur.parent)
        out.append(cur.parent)
        cur = by_name.get(cur.parent)  # type: ignore[assignment]
        if not cur:
            break
    return out


_NESTED_PANE_MARKERS = (
    "ExportDocuments",
    "ImportDocuments",
    "ActionPaneWeb",
    "AdoDSNPane",
    "ConnectionWeb",
    "InputChannel",
    "OutputSettings",
)


def _tb(label: str, ctrl: FormControl | None = None) -> ToolbarButton:
    if not ctrl:
        return ToolbarButton(label)
    return ToolbarButton(label, _resolve_control_image(ctrl), big=bool(ctrl.big))


def _global_toolbar(controls: list[FormControl]) -> list[ToolbarButton]:
    by_name = {c.name: c for c in controls if c.name}
    labels: list[ToolbarButton] = [ToolbarButton("Файл")]
    news: list[ToolbarButton] = []
    dels: list[ToolbarButton] = []
    other: list[ToolbarButton] = []
    for ctrl in controls:
        if ctrl.kind not in {"BUTTON", "COMMANDBUTTON", "MENUITEMBUTTON", "MENUBUTTON"}:
            continue
        chain = " ".join(_ancestor_names(ctrl, by_name))
        if any(m in chain or m in (ctrl.parent or "") for m in _NESTED_PANE_MARKERS):
            continue
        # только глобальный ActionPane (без родителя у ACTIONPANE) / NewDelete / ButtonGroup
        if not any(p in chain for p in ("ActionPane", "NewDeleteGroup", "ButtonGroup")) and ctrl.parent not in {
            "NewDeleteGroup",
            "ButtonGroup",
            "ActionPaneTab",
        }:
            continue
        lab = _button_label(ctrl)
        if not lab:
            continue
        low = lab.lower()
        item = _tb(lab, ctrl)
        if low.startswith("создать") and "пбд" not in low:
            news.append(item)
        elif low.startswith("удалить"):
            dels.append(item)
        elif all(b.label != lab for b in other + news + dels):
            other.append(item)
    if not news:
        news = [ToolbarButton("Создать")]
    if not dels:
        dels = [ToolbarButton("Удалить")]
    return labels + news + dels + other


def _action_pane_toolbar(controls: list[FormControl]) -> list[ToolbarButton]:
    """DFT/ListPage: кнопки ActionPaneHeader/ActionPane с NormalImage."""
    by_name = {c.name: c for c in controls if c.name}
    out: list[ToolbarButton] = [ToolbarButton("Файл")]
    for ctrl in controls:
        if ctrl.kind not in {"BUTTON", "COMMANDBUTTON", "MENUITEMBUTTON", "MENUBUTTON"}:
            continue
        chain = " ".join(_ancestor_names(ctrl, by_name))
        if "ActionPane" not in chain:
            continue
        lab = _button_label(ctrl)
        if not lab or lab.startswith("@"):
            continue
        if any(b.label == lab for b in out):
            continue
        out.append(_tb(lab, ctrl))
    return out


def _order_fields(fields: list[TableField], preferred: tuple[str, ...]) -> list[TableField]:
    by = {f.name: f for f in fields}
    ordered: list[TableField] = []
    for name in preferred:
        if name in by:
            ordered.append(by.pop(name))
    ordered.extend(by.values())
    return ordered


def _is_extcode_grid(ctrl: FormControl, controls: list[FormControl]) -> bool:
    blob = f"{ctrl.name} {ctrl.parent}".lower()
    if "extcode" in blob:
        return True
    parent = next((c for c in controls if c.name == ctrl.parent), None)
    return bool(parent and "extcode" in parent.name.lower())


def _fields_from_grid_children(ctrl: FormControl, controls: list[FormControl]) -> list[TableField]:
    methods: list[TableField] = []
    refs: list[TableField] = []
    plain: list[TableField] = []
    kind_ax = {
        "STRINGEDIT": "STRING",
        "COMBOBOX": "ENUM",
        "CHECKBOX": "ENUM",
        "DATEEDIT": "DATE",
        "TIMEEDIT": "TIME",
        "INTEDIT": "INT",
        "INT64EDIT": "INT64",
        "REALEDIT": "REAL",
        "REFERENCEGROUP": "STRING",
    }
    for c in controls:
        if c.parent != ctrl.name:
            continue
        if c.kind == "REFERENCEGROUP":
            fname = c.reference_field or c.data_field or "NumberSequenceId"
            refs.append(
                TableField(
                    name=fname,
                    label=c.caption or "Код номерной серии",
                    ax_type="STRING",
                )
            )
            continue
        if c.data_method and not c.data_field:
            methods.append(
                TableField(
                    name=c.data_method,
                    label=c.caption or ("Ссылка" if "label" in c.data_method.lower() else c.data_method),
                    ax_type="STRING",
                )
            )
            continue
        fname = c.data_field or c.data_method
        if not fname or c.kind not in _FIELD_CTRL_KINDS:
            continue
        plain.append(
            TableField(
                name=fname,
                label=c.caption,
                enum_type=c.enum_type,
                ax_type=kind_ax.get(c.kind, "STRING"),
            )
        )
    return methods + plain + refs


def _prioritize_fields(fields: list[TableField]) -> list[TableField]:
    primary = [f for f in fields if not f.name.lower().endswith("recid")]
    refs = [f for f in fields if f.name.lower().endswith("recid")]
    ordered = primary + refs
    return ordered[:8] if len(ordered) > 8 else ordered


def _resolve_grid_fields(
    ctrl: FormControl,
    controls: list[FormControl],
    datasources: list[FormDataSource],
    catalog: TableCatalog,
) -> tuple[str, list[TableField]]:
    ds_map = _ds_table_map(datasources)
    fields: list[TableField] = []
    ds_name = ctrl.data_source

    # ExtCode-вкладки часто без DataSource в XPO (framework) — синтетика
    if not ds_name and _is_extcode_grid(ctrl, controls):
        return "ExtCodeValue", list(_EXTCODE_FIELDS)

    child_fields = _fields_from_grid_children(ctrl, controls)
    if ds_name:
        table_name = ds_map.get(ds_name, ds_name)
        table = catalog.get(table_name) if table_name else None
    else:
        table_name = ""
        table = None

    kind_ax = {
        "STRINGEDIT": "STRING",
        "COMBOBOX": "ENUM",
        "CHECKBOX": "ENUM",
        "DATEEDIT": "DATE",
        "TIMEEDIT": "TIME",
        "INTEDIT": "INT",
        "INT64EDIT": "INT64",
        "REALEDIT": "REAL",
        "REFERENCEGROUP": "INT64",
    }
    explicit = [
        c
        for c in controls
        if c.data_field and c.parent == ctrl.name and c.kind in _FIELD_CTRL_KINDS
    ]
    if explicit:
        for c in explicit:
            tf = table.fields.get(c.data_field) if table else None
            if tf is None:
                tf = TableField(
                    name=c.data_field,
                    label=c.caption,
                    enum_type=c.enum_type,
                    ax_type=kind_ax.get(c.kind, "STRING"),
                )
            elif c.caption:
                tf = TableField(
                    name=tf.name,
                    label=c.caption,
                    extended_type=tf.extended_type,
                    enum_type=tf.enum_type or c.enum_type,
                    ax_type=tf.ax_type,
                    string_size=tf.string_size,
                )
            fields.append(tf)
    elif child_fields and (not table or "numbersequence" in (ds_name or "").lower()):
        fields = child_fields
    elif ctrl.data_group and table:
        fields = table.group_fields(ctrl.data_group)
        if not fields:
            fields = table.browse_fields()
    elif table:
        fields = table.browse_fields(8)
    elif child_fields:
        fields = child_fields
    elif ds_name and "numbersequence" in ds_name.lower():
        fields = list(_NUMSEQ_FIELDS)

    # не воровать primary DS формы для grid без DataSource
    if not ds_name:
        ds_name = "ExtCodeValue" if _is_extcode_grid(ctrl, controls) else (ctrl.name or "Grid")

    if ctrl.name == "LineSpec" or (
        (ctrl.data_source or "") == "PurchLine" and (ctrl.parent or "") == "LineViewLines"
    ):
        if table:
            fields = _order_fields(
                list(table.fields.values()) if not fields else fields,
                _PURCH_LINE_GRID_ORDER,
            )
            # если preferred нет в child-полях — взять из таблицы
            by = {f.name: f for f in (list(table.fields.values()))}
            ordered: list[TableField] = []
            for n in _PURCH_LINE_GRID_ORDER:
                if n in by:
                    ordered.append(by[n])
            fields = ordered[:8] if ordered else _prioritize_fields(fields)
    elif (ctrl.data_source or "") == "CustInvoiceTrans" or (
        ctrl.name == "Grid" and (ctrl.parent or "") == "InvoiceLines"
    ):
        by_line = {f.name: f for f in fields}
        if table:
            by_line.update(table.fields)
        ordered_line = []
        for n in _JOURNAL_LINE_ORDER:
            if n not in by_line:
                continue
            f = by_line[n]
            if n == "Name":
                f = TableField(
                    name=f.name,
                    label="Наименование продукта",
                    extended_type=f.extended_type,
                    enum_type=f.enum_type,
                    ax_type=f.ax_type or "STRING",
                    string_size=f.string_size,
                )
            ordered_line.append(f)
        fields = ordered_line[:10] if ordered_line else _prioritize_fields(fields)
    elif ctrl.name == "OverviewGrid" or (ctrl.parent or "") == "GridContainer":
        # Journal: колонки по канону журнала; SLD — ProfileId/Name
        by: dict[str, TableField] = {}
        if table:
            by.update(table.fields)
        for f in fields:
            by[f.name] = f
        journalish = any(n in by for n in ("InvoiceAccount", "InvoiceId", "LedgerVoucher"))
        if journalish:
            ordered: list[TableField] = []
            for n in _JOURNAL_OVERVIEW_ORDER:
                if n in by:
                    ordered.append(by[n])
            # Name часто с связанного DirParty
            if "Name" not in {f.name for f in ordered}:
                for f in fields:
                    if f.name == "Name":
                        # вставить после OrderAccount
                        idx = next((i for i, x in enumerate(ordered) if x.name == "OrderAccount"), -1)
                        ordered.insert(idx + 1 if idx >= 0 else len(ordered), f)
                        break
            fields = ordered[:12] if ordered else _prioritize_fields(fields)
        else:
            fields = _order_fields(fields, _OVERVIEW_FIELD_ORDER)[:8]
    elif "ExportDocumentsSetup" in (ctrl.name or ""):
        fields = _order_fields(fields, _NESTED_EXPORT_FIELD_ORDER)[:5]
    else:
        fields = _prioritize_fields(fields)
    if not fields:
        fields = [TableField(name="RecId", ax_type="INT64")]
    return ds_name, fields


def build_grids(
    controls: list[FormControl],
    datasources: list[FormDataSource],
    catalog: TableCatalog,
    row_count: int = ROW_COUNT,
) -> list[GridModel]:
    grids: list[GridModel] = []
    for ctrl in controls:
        if ctrl.kind != "GRID":
            continue
        ds_name, fields = _resolve_grid_fields(ctrl, controls, datasources, catalog)
        grids.append(
            GridModel(
                name=ctrl.name or f"Grid{len(grids)+1}",
                data_source=ds_name,
                data_group=ctrl.data_group,
                fields=fields,
                rows=sample_rows(fields, row_count),
            )
        )
    return grids


def _detail_group_from_ctrl(
    ctrl: FormControl,
    catalog: TableCatalog,
    ds_map: dict[str, str],
    children: dict[str, list[FormControl]] | None = None,
) -> DetailGroup | None:
    ds_name = ctrl.data_source
    table_name = ds_map.get(ds_name, ds_name)
    table = catalog.get(table_name) if table_name else None
    fields: list[TableField] = []
    # порядок полей как на форме (дети GROUP), иначе DataGroup таблицы
    if children is not None:
        seen: set[str] = set()
        for fc in children.get(ctrl.name, []):
            if fc.kind not in _FIELD_CTRL_KINDS:
                continue
            tf = _field_from_ctrl(fc, catalog, ds_map)
            if tf and tf.name not in seen:
                seen.add(tf.name)
                fields.append(tf)
    if not fields and ctrl.data_group and table:
        fields = table.group_fields(ctrl.data_group)
    if not fields and table and ctrl.data_group:
        fields = table.browse_fields(6)
    if not fields and not ctrl.caption:
        return None
    if not fields:
        return None
    title = ctrl.caption or (table.group_title(ctrl.data_group) if table and ctrl.data_group else ctrl.data_group)
    values = sample_rows(fields, 1)[0]
    return DetailGroup(name=ctrl.name or ctrl.data_group or ctrl.caption, title=title, fields=fields, values=values)


def _col_groups_from_page(
    page: FormControl,
    children: dict[str, list[FormControl]],
    catalog: TableCatalog,
    ds_map: dict[str, str],
) -> list[list[DetailGroup]]:
    """Колонки FastTab: *Left/*Mid/*Right или равномерный split при Columns>=2."""

    def _col_rank(name: str) -> int:
        n = name.lower()
        if n.endswith("left") or n.endswith("1"):
            return 0
        if n.endswith("mid") or "middle" in n or n.endswith("2"):
            return 1
        if n.endswith("right") or n.endswith("3"):
            return 2
        return 50

    roots = [
        c
        for c in children.get(page.name, [])
        if c.kind == "GROUP"
        and (
            c.name.lower().endswith(("left", "mid", "right", "middle"))
            or c.name in {"Group1", "Group2", "Group3"}
        )
    ]
    if roots:
        roots = sorted(roots, key=lambda c: (_col_rank(c.name), c.element_position, c.name))
        cols: list[list[DetailGroup]] = []
        for root in roots:
            bucket: list[DetailGroup] = []
            for child in children.get(root.name, []):
                if child.kind != "GROUP":
                    continue
                dg = _detail_group_from_ctrl(child, catalog, ds_map, children)
                if dg:
                    bucket.append(dg)
            if bucket:
                cols.append(bucket)
        if cols:
            return cols
    # прямые DataGroup на странице + Columns
    direct = [
        c
        for c in children.get(page.name, [])
        if c.kind == "GROUP" and c.style != "SplitterHorizontalContainer"
    ]
    groups: list[DetailGroup] = []
    for c in direct:
        nl = c.name.lower()
        if nl.endswith(("left", "mid", "right", "middle")) or c.name in {"Group1", "Group2", "Group3"}:
            continue
        dg = _detail_group_from_ctrl(c, catalog, ds_map, children)
        if dg:
            groups.append(dg)
    n = max(1, page.columns) if page.columns >= 2 else 1
    if n <= 1 or len(groups) <= 1:
        return [groups] if groups else []
    # раскидать по колонкам по порядку EP (уже отсортированы в children)
    cols = [[] for _ in range(n)]
    for i, g in enumerate(groups):
        cols[i % n].append(g)
    return [c for c in cols if c]


def _split_body_groups(
    body: FormControl,
    children: dict[str, list[FormControl]],
    catalog: TableCatalog,
    ds_map: dict[str, str],
) -> tuple[list[DetailGroup], list[DetailGroup]]:
    """Группы PageBody: при Columns>=2 — первая влево (как Main), остальные вправо."""
    left: list[DetailGroup] = []
    right: list[DetailGroup] = []
    kids = [c for c in children.get(body.name, []) if c.kind == "GROUP" and c.style != "SplitterHorizontalContainer"]
    groups: list[DetailGroup] = []
    for c in kids:
        if c.data_group:
            dg = _detail_group_from_ctrl(c, catalog, ds_map)
            if dg:
                groups.append(dg)
        elif c.caption:
            # Identification и т.п. без DataGroup — заголовок + явные поля/вложенный grid позже
            fields: list[TableField] = []
            for fc in _descendants(c.name, children):
                if fc.kind in _FIELD_CTRL_KINDS and (fc.data_field or fc.data_method):
                    tf = _field_from_ctrl(fc, catalog, ds_map)
                    if tf and tf.name not in {f.name for f in fields}:
                        fields.append(tf)
            if fields:
                groups.append(
                    DetailGroup(
                        name=c.name,
                        title=c.caption,
                        fields=fields,
                        values=sample_rows(fields, 1)[0],
                    )
                )
    if body.columns >= 2 and len(groups) >= 2:
        left = groups[:1]
        right = groups[1:]
    else:
        left = groups
    return left, right


def _strip_toolbar_for_tab(
    page_name: str,
    controls: list[FormControl],
    children: dict[str, list[FormControl]],
) -> list[ToolbarButton]:
    """ActionPane Style=Strip → кнопки без рамки; MENUBUTTON = has_submenu (▾)."""
    out: list[ToolbarButton] = []
    seen: set[str] = set()
    for pane in children.get(page_name, []):
        if pane.kind != "ACTIONPANE":
            continue
        if (pane.style or "").lower() != "strip":
            continue
        for tab in children.get(pane.name, []):
            if tab.kind != "ACTIONPANETAB":
                continue
            for bg in children.get(tab.name, []):
                if bg.kind != "BUTTONGROUP":
                    continue
                for node in children.get(bg.name, []):
                    if node.kind not in {"BUTTON", "COMMANDBUTTON", "MENUITEMBUTTON", "MENUBUTTON"}:
                        continue
                    if _is_strip_locale_skip(node.name):
                        continue
                    lab = _button_label(node)
                    if not lab or lab.startswith("@") or lab in seen:
                        continue
                    if lab == node.menu_item or lab == node.name:
                        if not node.text and not node.caption:
                            continue
                    seen.add(lab)
                    items: list[str] = []
                    if node.kind == "MENUBUTTON":
                        for child in children.get(node.name, []):
                            if child.kind not in {
                                "BUTTON",
                                "COMMANDBUTTON",
                                "MENUITEMBUTTON",
                                "MENUBUTTON",
                            }:
                                continue
                            if _is_strip_locale_skip(child.name):
                                continue
                            cl = _button_label(child)
                            if not cl or cl.startswith("@") or cl in items:
                                continue
                            if cl == child.menu_item or cl == child.name:
                                if not child.text and not child.caption:
                                    # сырой MenuItemName без title — всё равно показать
                                    if not child.menu_item:
                                        continue
                            items.append(cl)
                            if len(items) >= 14:
                                break
                    out.append(
                        ToolbarButton(
                            lab,
                            _parse_image_id(node.normal_image),
                            big=False,
                            has_submenu=(node.kind == "MENUBUTTON"),
                            menu_items=items,
                        )
                    )
                    if len(out) >= 18:
                        return out
    return out


def build_line_detail_tabs(
    controls: list[FormControl],
    datasources: list[FormDataSource],
    catalog: TableCatalog,
) -> list[TabModel]:
    """DFT LineDetailsTab (IndexTabs): вкладки деталей строки."""
    children = _children_map(controls)
    ds_map = _ds_table_map(datasources)
    line_root = next(
        (c for c in controls if c.kind == "TAB" and c.name == "LineDetailsTab"),
        None,
    )
    if not line_root:
        return []
    pages = sorted(
        (c for c in controls if c.kind == "TABPAGE" and c.parent == line_root.name),
        key=lambda c: (c.element_position, c.name),
    )
    tabs: list[TabModel] = []
    for page in pages:
        cap = page.caption or page.name
        if not cap or cap.startswith("@"):
            continue
        col_groups = _col_groups_from_page(page, children, catalog, ds_map)
        flat = [g for col in col_groups for g in col]
        if not flat and not col_groups:
            # прямые поля/группы без колонок
            for c in children.get(page.name, []):
                if c.kind != "GROUP":
                    continue
                dg = _detail_group_from_ctrl(c, catalog, ds_map, children)
                if dg:
                    flat.append(dg)
            if flat:
                col_groups = [flat]
        if not flat and not col_groups:
            continue
        tabs.append(
            TabModel(
                name=page.name,
                caption=cap,
                kind="details",
                left_groups=flat,
                col_groups=col_groups,
            )
        )
    return tabs


def build_tabs(
    controls: list[FormControl],
    datasources: list[FormDataSource],
    catalog: TableCatalog,
    grids: list[GridModel],
    *,
    style: str = "",
) -> list[TabModel]:
    children = _children_map(controls)
    by_name = {c.name: c for c in controls if c.name}
    grid_by_name = {g.name: g for g in grids}
    ds_map = _ds_table_map(datasources)
    tabs: list[TabModel] = []

    style_l = (style or "").lower()
    # TableOfContents: только страницы VerticalTabs (не вложенные FRM Controls)
    vtab_parents = {c.name for c in controls if c.kind == "TAB" and c.style == "VerticalTabs"}
    # DetailsFormTransaction: FastTabs заголовка (HeaderView), не все 30+ TABPAGE формы
    header_ft = next(
        (c for c in controls if c.kind == "TAB" and c.name == "HeaderDetailsTab" and c.style == "FastTabs"),
        None,
    )
    if style_l == "detailsformtransaction" and header_ft:
        pages = sorted(
            (c for c in controls if c.kind == "TABPAGE" and c.parent == header_ft.name),
            key=lambda c: (c.element_position, c.name),
        )
    else:
        pages = sorted(
            (
                c
                for c in controls
                if c.kind == "TABPAGE" and (not vtab_parents or c.parent in vtab_parents)
            ),
            key=lambda c: (c.element_position, c.name),
        )
    if not pages:
        pages = sorted(
            (c for c in controls if c.kind == "TABPAGE"),
            key=lambda c: (c.element_position, c.name),
        )

    for page in pages:
        desc = _descendants(page.name, children)
        toolbar: list[str] = []
        for c in desc:
            if c.kind in {"BUTTON", "COMMANDBUTTON", "MENUITEMBUTTON"}:
                lab = _button_label(c)
                if lab and lab not in toolbar:
                    toolbar.append(lab)

        body = next(
            (
                c
                for c in children.get(page.name, [])
                if c.kind == "GROUP" and (c.name.endswith("PageBody") or c.style == "TOCTopicSimple")
            ),
            None,
        )

        grid_ctrl = None
        if body and body.style == "TOCTopicSimple":
            grid_ctrl = next((c for c in _descendants(body.name, children) if c.kind == "GRID"), None)
        if not grid_ctrl:
            grid_ctrl = next((c for c in desc if c.kind == "GRID"), None)
        # на details-странице TOC nested grid (Identification) не делает всю страницу grid
        if body and body.style != "TOCTopicSimple" and grid_ctrl:
            # grid только если нет DataGroup-групп на body
            has_dg = any(c.data_group for c in children.get(body.name, []) if c.kind == "GROUP")
            if has_dg:
                grid_ctrl = None
        grid = grid_by_name.get(grid_ctrl.name) if grid_ctrl else None

        left: list[DetailGroup] = []
        right: list[DetailGroup] = []
        col_groups: list[list[DetailGroup]] = []
        col_roots = [c for c in desc if c.kind == "GROUP" and c.name in {"Group1", "Group2"}]
        page_parent = by_name.get(page.parent or "")
        is_header_ft = bool(page_parent and page_parent.style == "FastTabs")
        # DFT Header FastTabs / Setup Columns=3
        if style_l == "detailsformtransaction" or (is_header_ft and page.columns >= 2):
            col_groups = _col_groups_from_page(page, children, catalog, ds_map)
            flat = [g for col in col_groups for g in col]
            left, right = flat, []
        elif col_roots:
            for root in col_roots:
                bucket = left if root.name == "Group1" else right
                for child in _descendants(root.name, children):
                    if child.kind == "GROUP" and child.data_group:
                        dg = _detail_group_from_ctrl(child, catalog, ds_map, children)
                        if dg:
                            bucket.append(dg)
        elif body and (body.columns >= 2 or body.name.endswith("PageBody")):
            left, right = _split_body_groups(body, children, catalog, ds_map)
        else:
            # Journal: FieldGroup под GRID — не детали страницы
            page_grids = {c.name for c in children.get(page.name, []) if c.kind == "GRID"}
            for c in desc:
                if c.kind != "GROUP" or not c.data_group or c.name in {"Group1", "Group2"}:
                    continue
                if c.parent in page_grids:
                    continue
                dg = _detail_group_from_ctrl(c, catalog, ds_map, children)
                if dg:
                    left.append(dg)

        has_toc = any(c.style == "TOCTopicList" for c in desc)
        header_text = ""
        for c in desc:
            if c.kind == "STATICTEXT" and (c.style == "MainInstruction" or c.text):
                header_text = c.text or c.caption
                if c.style == "MainInstruction":
                    break
        help_text = page.help_text
        for c in desc:
            if c.name.lower() == "referencehelp" or (c.data_method and "help" in c.data_method.lower()):
                if not help_text:
                    help_text = c.help_text or page.help_text
                break

        # прямой GRID на вкладке (Journal Обзор/Строки) → всегда grid
        direct_grid = next((c for c in children.get(page.name, []) if c.kind == "GRID"), None)
        if has_toc:
            kind = "toc"
            if grid and (not grid.fields or grid.fields[0].name == "RecId"):
                grid = GridModel(
                    name=grid.name,
                    data_source=grid.data_source or "NumberSequenceReference",
                    data_group=grid.data_group,
                    fields=list(_NUMSEQ_FIELDS),
                    rows=sample_rows(list(_NUMSEQ_FIELDS), len(grid.rows) or ROW_COUNT),
                )
        elif direct_grid and grid:
            kind = "grid"
            left, right, col_groups = [], [], []
        elif grid and (not left and not right):
            kind = "grid"
        elif left or right:
            kind = "details"
        elif grid:
            kind = "grid"
        else:
            kind = "empty"

        # TOC/DFT details: не тащить Create/Delete с nested grid
        is_vtab_page = bool(page_parent and page_parent.style == "VerticalTabs")
        strip_tb = _strip_toolbar_for_tab(page.name, controls, children)
        if strip_tb:
            toolbar = strip_tb
        elif (is_vtab_page or style_l == "detailsformtransaction") and kind == "details":
            toolbar = []
        elif kind in {"grid", "toc"} and not toolbar:
            toolbar = ["Создать", "Удалить"] if kind == "grid" else toolbar
        else:
            news = [b for b in toolbar if b.lower().startswith("создать")]
            dels = [b for b in toolbar if b.lower().startswith("удалить")]
            other = [b for b in toolbar if b not in news and b not in dels]
            toolbar = news + dels + other

        cap = page.caption or page.name
        if style_l == "detailsformtransaction":
            if not left and not right and not col_groups and kind == "empty":
                continue
            if cap.startswith("@"):
                continue

        tabs.append(
            TabModel(
                name=page.name,
                caption=cap,
                kind=kind,
                toolbar=toolbar,
                grid=grid if kind in {"grid", "toc"} else None,
                left_groups=left,
                right_groups=right,
                col_groups=col_groups,
                header_text=header_text,
                help_text=help_text,
            )
        )
    return tabs


def resolve_active_tab(
    tab_models: list[TabModel],
    active: int | str | None,
    profile: dict[str, Any],
    *,
    style: str = "",
) -> int:
    if not tab_models:
        return 0
    if active is None and "active_tab" not in profile and (style or "").lower() == "simplelist":
        # SimpleList: по умолчанию вкладка с grid (Обзор), не details
        for i, t in enumerate(tab_models):
            if t.kind == "grid":
                return i
    if active is None:
        active = profile.get("active_tab", 0)
    if isinstance(active, str):
        key = active.strip().lower()
        if key.isdigit():
            return max(0, min(int(key), len(tab_models) - 1))
        for i, t in enumerate(tab_models):
            if t.name.lower() == key or t.caption.lower() == key:
                return i
        return 0
    try:
        idx = int(active)
    except (TypeError, ValueError):
        idx = 0
    return max(0, min(idx, len(tab_models) - 1))


def _field_from_ctrl(ctrl: FormControl, catalog: TableCatalog, ds_map: dict[str, str]) -> TableField | None:
    fname = ctrl.data_field or ctrl.reference_field or ctrl.data_method
    if not fname:
        return None
    table = catalog.get(ds_map.get(ctrl.data_source, ctrl.data_source)) if ctrl.data_source else None
    tf = table.fields.get(fname) if table else None
    if tf:
        return tf
    kind_ax = {
        "STRINGEDIT": "STRING",
        "COMBOBOX": "ENUM",
        "CHECKBOX": "ENUM",
        "DATEEDIT": "DATE",
        "TIMEEDIT": "TIME",
        "INTEDIT": "INT",
        "INT64EDIT": "INT64",
        "REALEDIT": "REAL",
        "REFERENCEGROUP": "STRING",
    }
    return TableField(
        name=fname,
        label=ctrl.caption,
        enum_type=ctrl.enum_type,
        ax_type=kind_ax.get(ctrl.kind, "STRING"),
    )


def build_simple_list_details(
    controls: list[FormControl],
    datasources: list[FormDataSource],
    catalog: TableCatalog,
    grids: list[GridModel],
    row_count: int = ROW_COUNT,
) -> SimpleListDetailsModel:
    children = _children_map(controls)
    ds_map = _ds_table_map(datasources)
    grid_by_name = {g.name: g for g in grids}

    list_grid = grid_by_name.get("OverviewGrid")
    if list_grid is None:
        list_grid = next((g for g in grids if "overview" in g.name.lower()), None)
    if list_grid is None and grids:
        list_grid = grids[0]
    if list_grid:
        list_grid.fields = _order_fields(list_grid.fields, _OVERVIEW_FIELD_ORDER)
        list_grid.rows = sample_rows(list_grid.fields, row_count)

    header_fields: list[TableField] = []
    for c in controls:
        if c.parent == "DetailsHeader" and (c.data_field or c.data_method):
            tf = _field_from_ctrl(c, catalog, ds_map)
            if tf:
                header_fields.append(tf)
    header_fields = _order_fields(header_fields, _OVERVIEW_FIELD_ORDER)
    # значения header = первая строка list grid по имени поля
    header_values: list[str] = []
    if list_grid and list_grid.rows:
        row0 = {f.name: v for f, v in zip(list_grid.fields, list_grid.rows[0])}
        for f in header_fields:
            header_values.append(row0.get(f.name) or sample_rows([f], 1)[0][0])
    else:
        header_values = sample_rows(header_fields, 1)[0] if header_fields else []

    fast_root = next((c for c in controls if c.kind == "TAB" and c.style == "FastTabs"), None)
    fast_tabs: list[FastTabModel] = []
    by_name = {c.name: c for c in controls if c.name}
    # как на типичных скринах: сначала Параметры/Подключение/Документы, web — ниже
    _FAST_ORDER = ("Parameters", "Connection", "ExportDocuments", "ImportDocuments", "ConnectionWeb")
    if fast_root:
        pages = [c for c in controls if c.kind == "TABPAGE" and c.parent == fast_root.name]

        def _fast_key(p: FormControl) -> tuple[int, str]:
            try:
                return (_FAST_ORDER.index(p.name), p.name)
            except ValueError:
                return (len(_FAST_ORDER), p.name)

        pages = sorted(pages, key=_fast_key)
        for page in pages:
            desc = _descendants(page.name, children)
            groups: list[DetailGroup] = []
            for c in desc:
                if c.kind != "GROUP" or not c.data_group:
                    continue
                # только прямые группы FastTab-страницы (не nested TabPage)
                if c.parent != page.name:
                    continue
                dg = _detail_group_from_ctrl(c, catalog, ds_map)
                if dg:
                    if list_grid and list_grid.rows:
                        row0 = {f.name: v for f, v in zip(list_grid.fields, list_grid.rows[0])}
                        dg.values = [row0.get(f.name, v) for f, v in zip(dg.fields, dg.values)]
                    groups.append(dg)
            # Параметры: основная группа раньше ЭДО/УКМ4
            if page.name == "Parameters" and len(groups) > 1:
                groups = sorted(
                    groups,
                    key=lambda g: (
                        0
                        if g.name.lower() in {"parameters", "parameters1", "group"} or g.title.lower() == "параметры"
                        else 1
                    ),
                )

            extra_fields: list[TableField] = []
            for c in desc:
                if c.kind not in _FIELD_CTRL_KINDS or not c.data_field:
                    continue
                ancs = _ancestor_names(c, by_name)
                # не брать поля с nested TABPAGE
                if any(
                    (by_name.get(a) and by_name[a].kind == "TABPAGE" and a != page.name) for a in ancs
                ):
                    continue
                parent = by_name.get(c.parent or "")
                if parent and parent.data_group:
                    continue
                tf = _field_from_ctrl(c, catalog, ds_map)
                if tf and tf.name not in {f.name for f in extra_fields}:
                    # DetailsHeader уже сверху
                    if c.parent == "DetailsHeader":
                        continue
                    extra_fields.append(tf)
            extra_values = sample_rows(extra_fields, 1)[0] if extra_fields else []
            if list_grid and list_grid.rows and extra_fields:
                row0 = {f.name: v for f, v in zip(list_grid.fields, list_grid.rows[0])}
                extra_values = [row0.get(f.name, v) for f, v in zip(extra_fields, extra_values)]

            nested_tab_ctrl = next((c for c in desc if c.kind == "TAB"), None)
            nested_tabs: list[str] = []
            nested_active = 0
            nested_toolbar: list[str] = []
            nested_grid: GridModel | None = None
            if nested_tab_ctrl:
                nested_pages = [c for c in controls if c.kind == "TABPAGE" and c.parent == nested_tab_ctrl.name]
                # Режим/Setup первым
                def _nest_key(p: FormControl) -> tuple[int, str]:
                    n = (p.name + " " + (p.caption or "")).lower()
                    if "setup" in n or "режим" in n:
                        return (0, p.name)
                    if "event" in n or "событ" in n:
                        return (1, p.name)
                    return (2, p.name)

                nested_pages = sorted(nested_pages, key=_nest_key)
                nested_tabs = [c.caption or c.name for c in nested_pages]
                nested_active = 0
                active_nested = nested_pages[0] if nested_pages else None
                if active_nested:
                    ndesc = _descendants(active_nested.name, children)
                    ng = next((c for c in ndesc if c.kind == "GRID"), None)
                    if ng:
                        nested_grid = grid_by_name.get(ng.name)
                        if nested_grid and "Export" in nested_grid.name:
                            nested_grid.fields = _order_fields(nested_grid.fields, _NESTED_EXPORT_FIELD_ORDER)[:5]
                            nested_grid.rows = sample_rows(nested_grid.fields, row_count)
                for c in desc:
                    if c.kind in {"BUTTON", "COMMANDBUTTON", "MENUITEMBUTTON"}:
                        lab = _button_label(c)
                        if lab.startswith("Создать") and "ПБД" not in lab and c.command == "260":
                            lab = "Добавить"
                        if lab and lab not in nested_toolbar:
                            nested_toolbar.append(lab)
                news = [b for b in nested_toolbar if b.lower().startswith(("добавить", "создать"))]
                dels = [b for b in nested_toolbar if b.lower().startswith("удалить")]
                other = [b for b in nested_toolbar if b not in news and b not in dels]
                nested_toolbar = news + dels + other

            fast_tabs.append(
                FastTabModel(
                    name=page.name,
                    caption=page.caption or page.name,
                    groups=groups,
                    extra_fields=extra_fields,
                    extra_values=extra_values,
                    nested_tabs=nested_tabs,
                    nested_active=nested_active,
                    nested_toolbar=nested_toolbar,
                    nested_grid=nested_grid,
                )
            )

    return SimpleListDetailsModel(
        list_grid=list_grid,
        header_fields=header_fields,
        header_values=header_values,
        fast_tabs=fast_tabs,
    )


def load_profile(profiles_dir: Path, form_name: str) -> dict[str, Any]:
    path = profiles_dir / f"{form_name}.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def find_xpo_for_form(xpo_dir: Path, form_name: str) -> Path:
    candidates = sorted(xpo_dir.glob("*.xpo"))
    if not candidates:
        raise FileNotFoundError(f"В {xpo_dir} нет .xpo")
    for path in candidates:
        text = _decode_xpo(path)
        if re.search(rf"FORM #{re.escape(form_name)}\b", text):
            return path
    raise FileNotFoundError(f"FORM #{form_name} не найден ни в одном XPO из {xpo_dir}")


def load_form_design(
    form_name: str,
    *,
    xpo_path: Path | None = None,
    xpo_dir: Path,
    profiles_dir: Path,
    catalog: TableCatalog | None = None,
    row_count: int = ROW_COUNT,
    active_tab: int | str | None = None,
) -> tuple[FormDesign, Path]:
    path = xpo_path or find_xpo_for_form(xpo_dir, form_name)
    text = _decode_xpo(path)
    block = extract_form_block(text, form_name)
    caption, style, data_source, controls = parse_design_controls(block)
    datasources = parse_datasources(block)
    cat = catalog or default_catalog()
    grids = build_grids(controls, datasources, cat, row_count=row_count)
    tab_models = build_tabs(controls, datasources, cat, grids, style=style)
    sld = None
    if (style or "").lower() == "simplelistdetails":
        sld = build_simple_list_details(controls, datasources, cat, grids, row_count=row_count)
    profile = load_profile(profiles_dir, form_name)
    idx = resolve_active_tab(tab_models, active_tab, profile, style=style)

    if (not caption or caption.startswith("@")) and datasources:
        tmeta = cat.get(datasources[0].table or datasources[0].name)
        if tmeta and tmeta.label:
            caption = _humanize_label(tmeta.label) or caption

    ribbon = None
    line_toolbar: list[ToolbarButton] = []
    line_grid = None
    line_tab_models: list[TabModel] = []
    dft_view = str(profile.get("dft_view") or "lines").lower()
    if (style or "").lower() == "detailsformtransaction":
        ribbon = build_ribbon(controls)
        line_toolbar = build_line_toolbar(controls)
        line_grid = pick_line_grid(grids, controls)
        line_tab_models = build_line_detail_tabs(controls, datasources, cat)

    design = FormDesign(
        form_name=form_name,
        caption=caption,
        style=style,
        data_source=data_source,
        controls=controls,
        datasources=datasources,
        grids=grids,
        tab_models=tab_models,
        sld=sld,
        ribbon=ribbon,
        dft_view=dft_view if dft_view in {"lines", "header"} else "lines",
        line_toolbar=line_toolbar,
        line_grid=line_grid,
        line_tab_models=line_tab_models,
        profile=profile,
        _active_tab=idx,
    )
    return design, path
