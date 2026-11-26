from __future__ import annotations

import re
from datetime import date, timedelta

from .aot_catalog import default_aot
from .table_meta import TableField

ROW_COUNT = 3


def sample_value(field: TableField, row_idx: int) -> str:
    """Тестовое значение по типу поля AX (row_idx 0..2)."""
    n = row_idx + 1
    kind = field.kind
    enum_name = field.resolved_enum
    et = (field.extended_type or "").lower()
    name = field.name.lower()
    aot = default_aot()

    if kind == "ENUM" or enum_name:
        em = aot.get_enum(enum_name) if enum_name else None
        if em and em.values:
            vals = [v for v in em.values if v.name.lower() not in {"none", "empty"}] or list(em.values)
            return vals[row_idx % len(vals)].title
        if (enum_name or "").lower() in {"noyes", "noyesid"} or any(
            k in name for k in ("posted", "active", "logging", "exportactive", "importactive")
        ):
            # первая строка часто «включено» как на скринах
            return "Да" if row_idx % 2 == 0 else "Нет"
        if "ack" in name:
            return ["Auto", "Manual", "None"][row_idx % 3]
        return f"{(enum_name or field.name)}{n}"

    if kind == "DATE":
        d = date(2026, 3, 1) + timedelta(days=row_idx * 7)
        return d.strftime("%d.%m.%Y")

    if kind == "TIME":
        return f"{8 + row_idx:02d}:30:00"

    if kind in {"INT", "INT64"}:
        edt = aot.get_edt(field.extended_type) if field.extended_type else None
        ref = (edt.reference_table if edt else "") or ""
        if "format" in name or "store" in name or "format" in ref.lower():
            return ["Слата", "Топ", "Гипер"][row_idx % 3]
        if "recid" in et or name.endswith("recid") or (edt and "recid" in (edt.extends or "").lower()):
            return str(1000 + n)
        if "retry" in name or "delay" in name or "resize" in name or "thread" in name or "count" in name:
            return str([0, 3, 5, 2, 100][row_idx % 5])
        return str(n * 10)

    if name == "purchqty":
        return ["96.0000", "234.0000", "12.0000"][row_idx % 3]
    if name == "purchprice":
        return ["45.50", "32.00", "89.90"][row_idx % 3]
    if name == "invoiceamount":
        return ["-698,1000", "1250,0000", "89,9000"][row_idx % 3]
    if kind == "REAL":
        return f"{n * 1.5:.2f}"

    if "classname" in name or name.endswith("class"):
        return [
            "RabbitIntEngineImp_SympOutDoc",
            "RabbitIntEngineImp_Response_JSON",
            "RabbitIntEngineImp_Infor",
        ][row_idx % 3]
    if "handlerinputclassdescription" in name or (name == "description" and "class" in (field.title or "").lower()):
        return [
            "Импорт документов Symphony",
            "Обработка ответного уведомления",
            "Входящий поток Infor",
        ][row_idx % 3]
    if name.lower() in {"extcodeid", "extcode"}:
        return ["Cust", "Vend", "Item"][row_idx % 3]
    if name.lower() == "extcodevalue":
        return [f"EXT-{n:04d}", f"1C-{n:04d}", f"SAP-{n:04d}"][row_idx % 3]
    if name.lower() == "referencelabel":
        return [
            "Журнал исходящих сообщений Rabbit",
            "Идентификатор входящего канала",
            "Номер пакета интеграции",
        ][row_idx % 3]
    if name.lower() == "numbersequenceid":
        return [f"Rab_{n}", f"RabIn_{n}", f"RabOut_{n}"][row_idx % 3]
    if "profileid" in name:
        return ["1C", "Axapta", "EDI.Sfera"][row_idx % 3]
    if "connectionstring" in name:
        return (
            "Provider=SQLNCLI11.1;Integrated Security=SSPI;Persist Security Info=False;"
            "Initial Catalog=AX;Data Source=localhost"
        )
    if "channelid" in name or name == "id":
        return ["CR_AG_OUT_Breakage", "cust_invoice.dax.response.queue", "INFORTOAX"][row_idx % 3]
    if "hostname" in name:
        return "smt4"
    if "exptablename" in name or name == "tablename":
        return ["TreasuryPaymentTable", "CustTable", "VendTable"][row_idx % 3]
    if "transtype" in name:
        return ["Платежные поручения", "Клиенты", "Поставщики"][row_idx % 3]
    if "username" in name or name == "password":
        return "root"
    if "appid" in name:
        return "AX2012"
    if "contenttype" in name:
        return "text/plain"
    if "virtualhost" in name or "replyto" in name or "routing" in name:
        return ""
    if name == "itemid":
        return ["10018135", "26929", "10018201"][row_idx % 3]
    if name in {"invoiceaccount", "orderaccount"}:
        return ["CST-000020", "CST-000021", "CST-000022"][row_idx % 3]
    if name == "invoiceid":
        return [f"КИ{n:09d}", f"КИ{n+1:09d}", f"КИ{n+2:09d}"][row_idx % 3]
    if name == "salesid":
        return [f"SO{n:08d}", f"SO{n+1:08d}", f"SO{n+2:08d}"][row_idx % 3]
    if name == "ledgervoucher":
        return [f"ВКНААААА{n:04d}", f"ВКНААААА{n+1:04d}", f"ВКНААААА{n+2:04d}"][row_idx % 3]
    if name == "currencycode":
        return "RUB"
    if name == "invoicingname":
        return ["Розничный покупатель", "ООО Альфа", "ИП Иванов"][row_idx % 3]
    if name in {"name", "itemname"} and "class" not in name:
        title_l = (field.title or "").lower()
        if any(k in title_l for k in ("продукт", "номенклат", "item")):
            return [
                "Вода питьевая негазированная 19л",
                "Вода Карачинская газ. 1.5л",
                "Сок яблочный 1л",
            ][row_idx % 3]
        return ["Розничный покупатель", "ООО Альфа", "ИП Иванов"][row_idx % 3]
    if name == "purchunit":
        return "шт"
    if name == "linenumber":
        return str(n)
    if name == "variantid":
        return ""
    if name == "procurementcategory":
        return ["", "Напитки", "Продукты"][row_idx % 3]
    if any(k in name for k in ("journal", "num", "code")) or (name.endswith("id") and "class" not in name):
        prefix = re.sub(r"[^A-Za-zА-Яа-я]", "", field.name)[:3].upper() or "ID"
        return f"{prefix}{n:05d}"
    if name == "description":
        return ["1С Платежные поручения", "Обмен с Axapta", "EDI Сфера"][row_idx % 3]
    if any(k in name for k in ("descr", "name", "text", "note")):
        return f"Тест {field.title} {n}"
    if "format" in name or "store" in name:
        return ["Слата", "Топ", "Гипер"][row_idx % 3]
    return f"{field.name}_{n}"


def sample_rows(fields: list[TableField], count: int = ROW_COUNT) -> list[list[str]]:
    return [[sample_value(f, i) for f in fields] for i in range(count)]
