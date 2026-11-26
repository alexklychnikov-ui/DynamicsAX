from __future__ import annotations

import argparse
from pathlib import Path

from .aot_catalog import default_aot
from .labels import label_store
from .pipeline import (
    DEFAULT_OUT,
    DEFAULT_PROFILES,
    DEFAULT_XPO_DIR,
    generate_form_image,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Сгенерировать JPEG/PNG макет формы AX по DESIGN из XPO",
    )
    parser.add_argument(
        "form_name",
        nargs="?",
        default=None,
        help="Имя формы AOT, например PriceDiscRevalTable",
    )
    parser.add_argument("--xpo", type=Path, default=None, help="Путь к .xpo (иначе поиск в XPO/)")
    parser.add_argument("--xpo-dir", type=Path, default=DEFAULT_XPO_DIR)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--profiles", type=Path, default=DEFAULT_PROFILES)
    parser.add_argument("--fmt", choices=("jpg", "jpeg", "png"), default="jpg")
    parser.add_argument("--rows", type=int, default=3, help="Тестовых строк на каждый grid/datasource")
    parser.add_argument(
        "--tab",
        default=None,
        help="Вкладка для отрисовки: индекс (0), Name или Caption. По умолчанию первая",
    )
    parser.add_argument(
        "--point",
        action="append",
        default=[],
        help=(
            "Красная рамка на элемент. Повторно. Примеры: "
            "'Тип площади' | field=AreaType | tab=Обзор | menu=Создать | fasttab=Подключение"
        ),
    )
    parser.add_argument(
        "--menu",
        default=None,
        help="Открыть меню strip/ribbon по подписи (MENUBUTTON → dropdown; leaf → рамка). Пример: Отгрузки",
    )
    parser.add_argument("--reload-labels", action="store_true", help="Перечитать AOT_cus/*.ald и выйти")
    args = parser.parse_args()

    if args.reload_labels:
        store = label_store()
        store.reload()
        aot = default_aot()
        print(f"Labels loaded: {store.count} from {store.ald_dir}")
        print(f"AOT catalog: {aot.aot_xpo.name} / {aot.index_db.name}")
        for sample in ("@MIK6566", "@SYS9039", "@SYS2952", "@MIK621", "@MIK239", "@SYS17795"):
            print(f"  {sample} = {store.get(sample, '?')}")
        edt = aot.get_edt("RetailStoreFormatRecId")
        print(f"  EDT RetailStoreFormatRecId label -> {aot.resolve_edt_label('RetailStoreFormatRecId')}")
        en = aot.get_enum("PriceMonitoringType")
        if en:
            print(f"  ENUM PriceMonitoringType: {[v.title for v in en.values]}")
        mi = aot.get_menuitem("PriceDiscRevalTrans")
        if mi:
            print(f"  FTM PriceDiscRevalTrans -> {mi.title}")
        return 0

    if not args.form_name:
        parser.error("form_name обязателен")

    out_path, design = generate_form_image(
        args.form_name,
        xpo_path=args.xpo,
        xpo_dir=args.xpo_dir,
        out_dir=args.out,
        profiles_dir=args.profiles,
        fmt=args.fmt,
        row_count=args.rows,
        active_tab=args.tab,
        point=args.point,
        menu=args.menu,
    )
    tab = design.active_tab_model
    print(f"OK: {design.form_name}")
    print(f"  file: {out_path}")
    print(f"  title: {design.title}")
    print(f"  style: {design.style or '-'}")
    print(f"  datasources: {', '.join(f'{d.name}->{d.table}' for d in design.datasources) or '-'}")
    print(f"  tabs: {', '.join(design.tabs) or '-'}")
    if design.is_simple_list_details and design.sld:
        lg = design.sld.list_grid
        print(f"  SLD list: {', '.join(f.title for f in lg.fields) if lg else '-'}")
        print(f"  SLD header: {', '.join(f.title for f in design.sld.header_fields)}")
        for ft in design.sld.fast_tabs:
            extra = f" nested={ft.nested_tabs}" if ft.nested_tabs else ""
            print(f"  FastTab {ft.caption}: groups={[g.title for g in ft.groups]}{extra}")
    elif tab:
        print(f"  active tab: [{design.active_tab}] {tab.caption} ({tab.kind})")
        if tab.toolbar:
            labs = [
                b.label if hasattr(b, "label") else str(b) for b in tab.toolbar
            ]
            print(f"  tab toolbar: {', '.join(labs)}")
        if tab.kind == "details":
            for side, groups in (("L", tab.left_groups), ("R", tab.right_groups)):
                for g in groups:
                    print(f"  {side} {g.title}: {', '.join(f.title for f in g.fields)}")
        else:
            print(f"  columns: {', '.join(design.grid_columns)}")
    else:
        print(f"  columns: {', '.join(design.grid_columns)}")
    for g in design.grids:
        print(f"  grid {g.name}: {len(g.rows)} rows x {len(g.fields)} fields")
    ann = design.profile.get("_annotate_result")
    if ann:
        print(f"  annotate: {'; '.join(ann)}")
    if design.open_menu:
        om = design.profile.get("_open_menu") or design.open_menu
        oi = design.profile.get("_open_menu_item")
        extra = f" item={oi}" if oi else ""
        print(f"  open_menu: {om}{extra}")
    if design.profile.get("_dft_view_auto"):
        print(
            f"  dft_view: {design.dft_view} (ds={design.profile.get('_dft_view_ds')})"
        )
    elif (design.style or "").lower() == "detailsformtransaction":
        print(f"  dft_view: {design.dft_view}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
