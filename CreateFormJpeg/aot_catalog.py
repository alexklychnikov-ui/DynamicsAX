from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .labels import label_store

# типы USERTYPE / элементов в CUS-индексе
EDT_TYPES = ("UTS", "UTR", "UTI", "UTW", "UTD", "UTT", "UTE", "UTZ", "UTG", "UTQ")


@dataclass
class EdtMeta:
    name: str
    element_type: str = ""
    label: str = ""
    help_text: str = ""
    extends: str = ""
    enum_type: str = ""
    reference_table: str = ""
    string_size: int = 0
    base_type: str = ""  # STRING/INT/INT64/REAL/DATE/TIME/ENUM


@dataclass
class EnumValue:
    name: str
    label: str = ""
    value: int | None = None

    @property
    def title(self) -> str:
        if self.label:
            if not self.label.startswith("@"):
                return self.label
            t = label_store().resolve(self.label, "")
            if t and not t.startswith("@"):
                return t
        return self.name


@dataclass
class EnumMeta:
    name: str
    label: str = ""
    values: list[EnumValue] = field(default_factory=list)

    @property
    def title(self) -> str:
        if self.label:
            t = label_store().resolve(self.label, "")
            if t and not t.startswith("@"):
                return t
        return self.name


@dataclass
class MenuItemMeta:
    name: str
    label: str = ""
    help_text: str = ""
    object_name: str = ""
    normal_image: str = ""

    @property
    def title(self) -> str:
        if self.label:
            t = label_store().resolve(self.label, "")
            if t and not t.startswith("@"):
                return t
        return self.name

    @property
    def image_id(self) -> int | None:
        s = (self.normal_image or "").strip().lstrip("#")
        if s.isdigit():
            v = int(s)
            return v or None
        return None


def _decode(raw: bytes) -> str:
    # CUS AOT export — UTF-8; cp1251 первым даёт mojibake на кириллице.
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1251", errors="replace")


def _prop(block: str, key: str) -> str:
    m = re.search(rf"(?m)^[ \t]*{re.escape(key)}[ \t]+#?(.*?)\s*$", block.replace("\r\n", "\n"))
    return m.group(1).strip() if m else ""


def parse_edt(text: str, name: str, element_type: str) -> EdtMeta:
    # USERTYPE #Name \n TYPE \n PROPERTIES
    m = re.search(
        rf"(?ms)USERTYPE #{re.escape(name)}\s+(\w+)\s+PROPERTIES\s+(.*?)^\s+ENDPROPERTIES",
        text,
    )
    if not m:
        # fallback: first PROPERTIES
        m2 = re.search(r"(?ms)PROPERTIES\s+(.*?)^\s+ENDPROPERTIES", text)
        props = m2.group(1) if m2 else text[:1200]
        base = ""
    else:
        base = m.group(1).upper()
        props = m.group(2)
    size_s = _prop(props, "StringSize")
    return EdtMeta(
        name=name,
        element_type=element_type,
        label=_prop(props, "Label"),
        help_text=_prop(props, "HelpText") or _prop(props, "Help"),
        extends=_prop(props, "Extends"),
        enum_type=_prop(props, "EnumType"),
        reference_table=_prop(props, "ReferenceTable"),
        string_size=int(size_s) if size_s.isdigit() else 0,
        base_type=base,
    )


def parse_enum(text: str, name: str) -> EnumMeta:
    head = re.search(r"(?ms)ENUMTYPE #\w+\s+PROPERTIES\s+(.*?)^\s+ENDPROPERTIES", text)
    label = _prop(head.group(1), "Label") if head else ""
    values: list[EnumValue] = []
    # #Top / PROPERTIES / Name #Top / Label / EnumValue
    for m in re.finditer(
        r"(?ms)^\s+#(\w+)\s+PROPERTIES\s+(.*?)^\s+ENDPROPERTIES",
        text,
    ):
        props = m.group(2)
        vname = _prop(props, "Name") or m.group(1)
        # skip enum header props block that has Name=enum itself
        if vname == name and _prop(props, "Origin"):
            continue
        if "EnumValue" not in props and _prop(props, "Label") and vname == name:
            continue
        ev = _prop(props, "EnumValue")
        # only members with EnumValue or distinct from type name
        if ev == "" and vname == name:
            continue
        values.append(
            EnumValue(
                name=vname,
                label=_prop(props, "Label"),
                value=int(ev) if ev.lstrip("-").isdigit() else None,
            )
        )
    # filter accidental duplicates of type properties
    values = [v for v in values if v.name != name or v.value is not None]
    return EnumMeta(name=name, label=label, values=values)


def parse_menuitem(text: str, name: str) -> MenuItemMeta:
    m = re.search(r"(?ms)PROPERTIES\s+(.*?)^\s+ENDPROPERTIES", text)
    props = m.group(1) if m else text
    return MenuItemMeta(
        name=name,
        label=_prop(props, "Label"),
        help_text=_prop(props, "HelpText"),
        object_name=_prop(props, "Object"),
        normal_image=_prop(props, "NormalImage"),
    )


class AotCatalog:
    """Универсальный доступ к CUS AOT через indexXPO_cus + PrivateProject_CUS_Layer_Export.xpo."""

    def __init__(
        self,
        aot_xpo: Path | None = None,
        index_db: Path | None = None,
    ):
        root = Path(__file__).resolve().parent.parent
        self.aot_xpo = aot_xpo or (root / "AOT_cus" / "PrivateProject_CUS_Layer_Export.xpo")
        self.index_db = index_db or (root / "indexXPO_cus" / "xpo_index.db")
        self._edt: dict[str, EdtMeta] = {}
        self._enum: dict[str, EnumMeta] = {}
        self._menu: dict[str, MenuItemMeta] = {}
        self._raw_miss: set[tuple[str, str]] = set()

    @property
    def available(self) -> bool:
        return self.aot_xpo.exists() and self.index_db.exists()

    def _read_element(self, element_type: str, name: str) -> str | None:
        key = (element_type, name)
        if key in self._raw_miss:
            return None
        if not self.available:
            return None
        con = sqlite3.connect(str(self.index_db))
        row = con.execute(
            "SELECT file_position, size FROM elements WHERE element_type=? AND element_name=?",
            (element_type, name),
        ).fetchone()
        con.close()
        if not row:
            self._raw_miss.add(key)
            return None
        pos, size = row
        with self.aot_xpo.open("rb") as f:
            f.seek(pos)
            return _decode(f.read(size))

    def get_edt(self, name: str) -> EdtMeta | None:
        if not name:
            return None
        if name in self._edt:
            return self._edt[name]
        for et in EDT_TYPES:
            text = self._read_element(et, name)
            if text:
                meta = parse_edt(text, name, et)
                self._edt[name] = meta
                return meta
        self._edt[name] = EdtMeta(name=name)  # negative cache placeholder
        return None

    def resolve_edt_label(self, name: str, depth: int = 0) -> str:
        if not name or depth > 6:
            return ""
        edt = self.get_edt(name)
        if not edt or not edt.name:
            return ""
        if edt.label:
            t = label_store().resolve(edt.label, "")
            if t and not t.startswith("@"):
                return t
        if edt.extends:
            return self.resolve_edt_label(edt.extends, depth + 1)
        return ""

    def get_enum(self, name: str) -> EnumMeta | None:
        if not name:
            return None
        if name in self._enum:
            return self._enum[name]
        # well-known SYS enums (часто нет в CUS-экспорте)
        if name == "NoYes":
            # В CUS-слое часто нет DBE NoYes — фиксируем канонические значения
            meta = EnumMeta(
                name="NoYes",
                values=[
                    EnumValue("No", label="", value=0),
                    EnumValue("Yes", label="", value=1),
                ],
            )
            # title через прямые русские подписи в sample/title helper
            meta.values[0].label = "Нет"
            meta.values[1].label = "Да"
            self._enum[name] = meta
            return meta
        if name == "AllOpenPosted":
            meta = EnumMeta(
                name="AllOpenPosted",
                values=[
                    EnumValue("All", "Все", 0),
                    EnumValue("Open", "Открыто", 1),
                    EnumValue("Posted", "Разнесено", 2),
                ],
            )
            self._enum[name] = meta
            return meta
        text = self._read_element("DBE", name)
        if not text:
            self._enum[name] = EnumMeta(name=name)
            return None
        meta = parse_enum(text, name)
        self._enum[name] = meta
        return meta

    def get_menuitem(self, name: str) -> MenuItemMeta | None:
        if not name:
            return None
        if name in self._menu:
            return self._menu[name]
        text = self._read_element("FTM", name)
        if not text:
            self._menu[name] = MenuItemMeta(name=name)
            return None
        meta = parse_menuitem(text, name)
        self._menu[name] = meta
        return meta


@lru_cache(maxsize=1)
def default_aot() -> AotCatalog:
    return AotCatalog()
