from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .aot_catalog import AotCatalog, default_aot
from .labels import label_store

# Поля/EDT из SYS-слоя, которых нет в CUS-экспорте
_FIELD_TITLE_FALLBACK = {
    "Posted": "Разнесено",
    "Description": "Описание",
    "Descr": "Описание",
    "Name": "Наименование продукта",
    "ChannelName": "Название",
    "HostName": "Имя сервера",
    "UserName": "Имя оператора",
    "Password": "Пароль",
    "FromDate": "Дата с",
    "ToDate": "Дата по",
    "ItemId": "Код номенклатуры",
    "Qty": "Количество",
    "PurchQty": "Количество",
    "PurchUnit": "Единица измер.",
    "PurchPrice": "Цена",
    "LineNumber": "Номер строки",
    "ProcurementCategory": "Категория закупаемой продукции",
    "VariantId": "Номер варианта",
    "InventLocationId": "Склад",
    "UnitId": "Ед. изм.",
    "RecId": "RecId",
    "ThreadTasks": "ThreadTasks",
    "QueueTaskProcessingTime": "QueueTaskProcessingTime",
    "HandlerInputClassDescription": "Класс обработчик",
    "RabbitConnectTimeoutErrorRepeat": "Количество попыток",
    "AckMode": "Режим Ack",
    "ExtCodeId": "Код",
    "ExtCodeValue": "Внешний код",
    "NumberSequenceId": "Код номерной серии",
    "referenceLabel": "Ссылка",
    "referenceHelp": "Описание",
    "OdbcDsnName": "Имя ODBC источника",
    "ConnectionString": "Строка подключения",
    "PurchPoolId": "Кластер",
    "ItemBuyerGroupId": "Ответственный",
    "WorkerPurchPlacer": "Приемщик заказа",
    "LanguageId": "Язык",
    "ChangeRequestRequired": "Требовать запрос на изменение",
    "Requester": "Заявитель",
    "TaxGroup": "Налоговая группа",
    "TransactionCode": "Код операции",
    "InvoiceGTDId_RU": "Номер ГТД",
    "VATNum": "Рег. номер НДС",
    # CustInvoiceJour Overview
    "InvoiceAccount": "Счет накладной",
    "SalesId": "Заказ на продажу",
    "InvoiceDate": "Дата",
    "InvoiceId": "Накладная",
    "LedgerVoucher": "Ваучер",
    "OrderAccount": "Счет клиента",
    "CurrencyCode": "Валюта",
    "InvoiceAmount": "Сумма накладной",
    "InvoicePostingType_RU": "Тип разноски",
    "InvoicingName": "Краткое наименование",
    "CreatedDateTime": "Дата и время создания",
    "Name": "Название",
    "InclTax": "Цены включают НДС",
    "PostingProfile": "Профиль разноски",
    "SettleVoucher": "Сальдирование ваучера",
    "NumberSequenceGroup": "Группа номерных серий",
    "AccountingDate": "Дата учёта",
    "SkipAutoPost": "Не разносить автоматически",
    "SkipAutoPostBy": "Автор запрета авторазноски",
}


@dataclass
class TableField:
    name: str
    label: str = ""
    extended_type: str = ""
    enum_type: str = ""
    ax_type: str = ""  # STRING/INT/REAL/DATE/ENUM/TIME/...
    string_size: int = 0
    help_text: str = ""

    @property
    def kind(self) -> str:
        t = (self.ax_type or "").upper()
        if t in {"STRING", "INT", "INT64", "INTEGER", "REAL", "DATE", "TIME", "ENUM"}:
            return "INT" if t == "INTEGER" else t
        if self.enum_type:
            return "ENUM"
        aot = default_aot()
        if self.extended_type:
            edt = aot.get_edt(self.extended_type)
            if edt and edt.base_type:
                bt = edt.base_type.upper()
                if bt in {"STRING", "INT", "INT64", "REAL", "DATE", "TIME", "ENUM"}:
                    return bt
            if edt and edt.enum_type:
                return "ENUM"
        et = self.extended_type.lower()
        name = self.name.lower()
        if "date" in et or name.endswith("date"):
            return "DATE"
        if ("time" in et and "date" not in et) or name.endswith("time"):
            return "TIME"
        if any(k in et for k in ("qty", "amount", "percent")) or et.endswith("real") or et == "real":
            return "REAL"
        if "recid" in et or name.endswith("recid"):
            return "INT64"
        if any(k in et for k in ("name", "descr", "id", "code", "num", "journal")) or self.string_size:
            return "STRING"
        if any(k in et for k in ("int", "count", "days")):
            return "INT"
        return "STRING"

    @property
    def resolved_enum(self) -> str:
        if self.enum_type:
            return self.enum_type
        if self.extended_type:
            edt = default_aot().get_edt(self.extended_type)
            if edt and edt.enum_type:
                return edt.enum_type
        return ""

    @property
    def title(self) -> str:
        aot = default_aot()
        # 1) Label поля
        if self.label:
            t = label_store().resolve(self.label, "")
            if t and not t.startswith("@"):
                return t
        # 1b) RecId-ссылки без своего Label — не брать чужой EDT caption
        if self.name.lower().endswith("recid") and self.name.lower() != "recid":
            if self.name in _FIELD_TITLE_FALLBACK:
                return _FIELD_TITLE_FALLBACK[self.name]
            return "Ссылка"
        # 2) Label EDT (+ Extends chain)
        if self.extended_type:
            t = aot.resolve_edt_label(self.extended_type)
            if t:
                return t
        # 3) Label enum (поле типа enum без своего Label) — игнор пустых/битых (ABC)
        en = self.resolved_enum
        if en:
            em = aot.get_enum(en)
            if em and em.values and em.title and em.title != en:
                return em.title
        # 4) известные SYS-поля без EDT в CUS
        if self.name in _FIELD_TITLE_FALLBACK:
            return _FIELD_TITLE_FALLBACK[self.name]
        # 5) fallback
        return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", self.name)


_SYSTEM_FIELDS = {
    "dataareaid",
    "recversion",
    "recid",
    "tableid",
    "partition",
    "modifiedby",
    "modifieddatetime",
    "modifiedtransactionid",
    "createdby",
    "createddatetime",
    "createdtransactionid",
    "del_modifiedtime",
    "del_createdtime",
}


@dataclass
class TableMeta:
    name: str
    label: str = ""
    fields: dict[str, TableField] = field(default_factory=dict)
    groups: dict[str, list[str]] = field(default_factory=dict)
    group_labels: dict[str, str] = field(default_factory=dict)

    def group_fields(self, group_name: str) -> list[TableField]:
        key = None
        for g in self.groups:
            if g.lower() == group_name.lower():
                key = g
                break
        if key is None:
            # AutoBrowse / AutoReport — типичные AX auto-группы
            if group_name.lower() in {"autobrowse", "autoreport", "autojoin"}:
                return self.browse_fields()
            return []
        out: list[TableField] = []
        for fname in self.groups[key]:
            f = self.fields.get(fname) or self.fields.get(fname.lstrip("#"))
            if f:
                out.append(f)
            else:
                out.append(TableField(name=fname.lstrip("#")))
        return out

    def group_title(self, group_name: str) -> str:
        for g, lab in self.group_labels.items():
            if g.lower() == group_name.lower():
                if lab:
                    t = label_store().resolve(lab, "")
                    if t and not t.startswith("@"):
                        return t
                break
        return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", group_name)

    def browse_fields(self, limit: int = 12) -> list[TableField]:
        out: list[TableField] = []
        for f in self.fields.values():
            if f.name.lower() in _SYSTEM_FIELDS:
                continue
            out.append(f)
            if len(out) >= limit:
                break
        return out or [TableField(name="RecId", ax_type="INT64")]


def _decode(raw: bytes) -> str:
    # CUS AOT export — UTF-8; cp1251 первым даёт ложный «успех» и mojibake.
    if raw.startswith(b"\xef\xbb\xbf"):
        text = raw.decode("utf-8-sig")
    else:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp1251", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _prop(block: str, key: str) -> str:
    m = re.search(rf"(?m)^[ \t]*{re.escape(key)}[ \t]+#?(.*?)\s*$", block.replace("\r\n", "\n"))
    return m.group(1).strip() if m else ""


def parse_table_meta(text: str, table_name: str) -> TableMeta:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    meta = TableMeta(name=table_name)
    head = text[:800]
    meta.label = _prop(head, "Label")

    for m in re.finditer(r"(?ms)^\s+FIELD #(\w+)\s+(\w+)\s+PROPERTIES\s+(.*?)^\s+ENDPROPERTIES", text):
        fname, ax_type, props = m.group(1), m.group(2), m.group(3)
        size_s = _prop(props, "StringSize")
        meta.fields[fname] = TableField(
            name=fname,
            label=_prop(props, "Label"),
            extended_type=_prop(props, "ExtendedDataType"),
            enum_type=_prop(props, "EnumType"),
            ax_type=ax_type,
            string_size=int(size_s) if size_s.isdigit() else 0,
            help_text=_prop(props, "HelpText"),
        )

    # Важно: после GROUPS \s+ нельзя глотать отступ первого GROUP.
    gm = re.search(r"(?ms)^\s+GROUPS\s*\n(.*)^\s+ENDGROUPS\b", text)
    if gm:
        block = gm.group(1)
        raw_groups: dict[str, list[str]] = {}
        for g in re.finditer(r"(?ms)(?:^|\n)[ \t]*GROUP #(\w+)\s+(.*?)(?:^|\n)[ \t]*ENDGROUP\b", block):
            gname, body = g.group(1), g.group(2)
            props_m = re.search(r"(?ms)PROPERTIES\s+(.*?)ENDPROPERTIES", body)
            props = props_m.group(1) if props_m else ""
            meta.group_labels[gname] = _prop(props, "Label")
            gf = re.search(r"(?ms)GROUPFIELDS\s+(.*?)ENDGROUPFIELDS", body)
            raw_groups[gname] = re.findall(r"#(\w+)", gf.group(1) if gf else "")
        group_names = {g.lower() for g in raw_groups}
        for gname, fnames in raw_groups.items():
            meta.groups[gname] = [
                n for n in fnames if n in meta.fields or n.lower() not in group_names
            ]
    return meta


class TableCatalog:
    def __init__(
        self,
        aot_xpo: Path | None = None,
        index_db: Path | None = None,
        aot: AotCatalog | None = None,
    ):
        root = Path(__file__).resolve().parent.parent
        self.aot_xpo = aot_xpo or (root / "AOT_cus" / "PrivateProject_CUS_Layer_Export.xpo")
        self.index_db = index_db or (root / "indexXPO_cus" / "xpo_index.db")
        self.aot = aot or default_aot()
        self._cache: dict[str, TableMeta] = {}

    @property
    def available(self) -> bool:
        return self.aot_xpo.exists() and self.index_db.exists()

    def get(self, table_name: str) -> TableMeta | None:
        if table_name in self._cache:
            return self._cache[table_name]
        if not self.available:
            return None
        con = sqlite3.connect(str(self.index_db))
        row = con.execute(
            "SELECT file_position, size FROM elements WHERE element_type=? AND element_name=?",
            ("DBT", table_name),
        ).fetchone()
        con.close()
        if not row:
            return None
        pos, size = row
        with self.aot_xpo.open("rb") as f:
            f.seek(pos)
            raw = f.read(size)
        meta = parse_table_meta(_decode(raw), table_name)
        self._cache[table_name] = meta
        return meta


@lru_cache(maxsize=1)
def default_catalog() -> TableCatalog:
    return TableCatalog()
