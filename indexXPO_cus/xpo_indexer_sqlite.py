#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SQLite индексатор для полнотекстового поиска в XPO файлах.

file_position и size — байтовые смещения в исходном XPO (как в parse_object_from_index).
"""
import re
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Паттерны имён на сырых байтах (ASCII-совместимые маркеры XPO)
NAME_PATTERNS: Dict[bytes, bytes] = {
    b"CLS": rb"CLASS\s+#(\w+)",
    b"DBT": rb"TABLE\s+#(\w+)",
    b"TAB": rb"TABLE\s+#(\w+)",
    b"FRM": rb"FORM\s+#(\w+)",
    b"MCR": rb"MACRO\s+#(\w+)",
    b"ENU": rb"ENUM\s+#(\w+)",
    b"DBE": rb"ENUMTYPE\s+#(\w+)",
    b"EDT": rb"EDT\s+#(\w+)",
    b"UTG": rb"USERTYPE\s+#(\w+)",
    b"SPV": rb"PRIVILEGE\s+#(\w+)",
    b"JOB": rb"JOB\s+#(\w+)",
    b"MAP": rb"MAP\s+#(\w+)",
    b"QTY": rb"QUERY\s+#(\w+)",
    b"PRN": rb"PROJECT\s+#(\w+)",
    b"FTM": rb"MENUITEM\s+#(\w+)",
    b"MNU": rb"MENU\s+#(\w+)",
}

METHOD_ELEMENT_TYPES = frozenset({b"CLS", b"DBT", b"TAB", b"FRM"})
ELEMENT_MARKER = re.compile(rb"^\*\*\*Element:\s*(\w+)", re.MULTILINE)
SOURCE_METHOD_PATTERN = re.compile(rb"SOURCE\s+#(\w+)")


class XPOSQLiteIndexer:
    def __init__(self, xpo_file_path: str, db_file: str = "xpo_index.db"):
        self.xpo_file_path = Path(xpo_file_path)
        self.db_file = Path(db_file)
        self.conn = None

    def create_database(self):
        """Создает структуру базы данных."""
        if self.db_file.exists():
            print(f"Удаление существующей базы данных: {self.db_file}")
            self.db_file.unlink()

        self.conn = sqlite3.connect(self.db_file)
        cursor = self.conn.cursor()

        cursor.execute(
            """
            CREATE TABLE elements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                element_type TEXT NOT NULL,
                element_name TEXT NOT NULL,
                file_position INTEGER NOT NULL,
                size INTEGER NOT NULL,
                method_count INTEGER DEFAULT 0,
                UNIQUE(element_type, element_name)
            )
        """
        )

        cursor.execute(
            """
            CREATE TABLE methods (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                element_id INTEGER,
                method_name TEXT NOT NULL,
                FOREIGN KEY (element_id) REFERENCES elements(id)
            )
        """
        )

        cursor.execute("CREATE INDEX idx_element_type ON elements(element_type)")
        cursor.execute("CREATE INDEX idx_element_name ON elements(element_name)")
        cursor.execute("CREATE INDEX idx_method_name ON methods(method_name)")
        cursor.execute("CREATE INDEX idx_element_id ON methods(element_id)")

        try:
            cursor.execute(
                """
                CREATE VIRTUAL TABLE elements_fts USING fts5(
                    element_name,
                    element_type,
                    methods,
                    content='elements',
                    content_rowid='id'
                )
            """
            )
        except sqlite3.OperationalError as e:
            if "fts5" in str(e).lower():
                print("Внимание: FTS5 не доступен, создаю без полнотекстового поиска")
            else:
                raise

        self.conn.commit()
        print(f"База данных создана: {self.db_file}")

    def index_file(self):
        """Индексирует XPO файл (байтовые смещения)."""
        print(f"Индексация файла: {self.xpo_file_path}")

        if not self.xpo_file_path.exists():
            raise FileNotFoundError(f"Файл не найден: {self.xpo_file_path}")

        print("Чтение файла (binary)...")
        raw = self.xpo_file_path.read_bytes()
        file_size_mb = len(raw) / 1024 / 1024
        print(f"Размер файла: {file_size_mb:.2f} MB")

        elements = list(ELEMENT_MARKER.finditer(raw))
        total = len(elements)
        print(f"Найдено элементов: {total}")

        cursor = self.conn.cursor()
        has_fts5 = False
        try:
            cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='elements_fts'"
            )
            has_fts5 = cursor.fetchone() is not None
        except sqlite3.OperationalError:
            pass

        processed = 0
        skipped = 0
        replaced = 0

        for i, element_match in enumerate(elements):
            if i % 500 == 0 and i > 0:
                progress = (i / total) * 100
                print(f"Обработано: {i}/{total} ({progress:.1f}%)")
                self.conn.commit()

            element_type = element_match.group(1)
            start_pos = element_match.start()
            end_pos = elements[i + 1].start() if i + 1 < len(elements) else len(raw)
            size = end_pos - start_pos
            chunk = raw[start_pos:end_pos]

            element_name, quality = self._extract_element_name(element_type, chunk)
            if not element_name:
                skipped += 1
                continue

            methods: List[str] = []
            if element_type in METHOD_ELEMENT_TYPES:
                methods = self._extract_methods(chunk)

            try:
                cursor.execute(
                    """
                    INSERT INTO elements (element_type, element_name, file_position, size, method_count)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        element_type.decode("ascii", errors="ignore"),
                        element_name,
                        start_pos,
                        size,
                        len(methods),
                    ),
                )
                element_id = cursor.lastrowid
                inserted = True
            except sqlite3.IntegrityError:
                inserted, element_id, did_replace = self._resolve_duplicate(
                    cursor, element_type, element_name, start_pos, size, len(methods), quality, chunk
                )
                if did_replace:
                    replaced += 1
                if not inserted:
                    skipped += 1
                    continue

            for method_name in methods:
                cursor.execute(
                    "INSERT INTO methods (element_id, method_name) VALUES (?, ?)",
                    (element_id, method_name),
                )

            if has_fts5 and inserted:
                methods_str = " ".join(methods)
                cursor.execute(
                    """
                    INSERT INTO elements_fts (rowid, element_name, element_type, methods)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        element_id,
                        element_name,
                        element_type.decode("ascii", errors="ignore"),
                        methods_str,
                    ),
                )

            processed += 1

        self.conn.commit()
        print("\nИндексация завершена!")
        print(f"Обработано элементов: {processed}")
        print(f"Пропущено: {skipped}")
        print(f"Заменено (лучший offset): {replaced}")

    def _extract_element_name(self, element_type: bytes, chunk: bytes) -> Tuple[Optional[str], int]:
        """
        Имя элемента и «качество» (2 = маркер TABLE/CLASS/… совпадает с именем в начале блока).
        """
        pattern = NAME_PATTERNS.get(element_type)
        if pattern:
            match = re.search(pattern, chunk)
            if match:
                name = match.group(1).decode("ascii", errors="ignore")
                return name, 2

        # Fallback: Name # в PROPERTIES (низкий приоритет)
        name_match = re.search(rb"Name\s+#(\w+)", chunk[:50_000])
        if name_match:
            return name_match.group(1).decode("ascii", errors="ignore"), 0

        first_line_match = re.search(rb"^\s*(\w+)\s+#(\w+)", chunk[:20_000], re.MULTILINE)
        if first_line_match:
            return first_line_match.group(2).decode("ascii", errors="ignore"), 0

        return None, 0

    def _resolve_duplicate(
        self,
        cursor,
        element_type: bytes,
        element_name: str,
        start_pos: int,
        size: int,
        method_count: int,
        quality: int,
        chunk: bytes,
    ) -> Tuple[bool, Optional[int], bool]:
        """При дубликате (type, name) оставляем запись с лучшим quality и валидным маркером."""
        et = element_type.decode("ascii", errors="ignore")
        cursor.execute(
            """
            SELECT id, file_position, size, method_count
            FROM elements
            WHERE element_type = ? AND element_name = ?
            """,
            (et, element_name),
        )
        row = cursor.fetchone()
        if not row:
            return False, None, False

        old_id, old_pos, old_size, _old_mc = row
        old_quality = self._quality_at_position(element_type, element_name, old_pos, old_size)

        if quality <= old_quality:
            return False, None, False

        cursor.execute(
            "DELETE FROM methods WHERE element_id = ?",
            (old_id,),
        )
        cursor.execute(
            """
            UPDATE elements
            SET file_position = ?, size = ?, method_count = ?
            WHERE id = ?
            """,
            (start_pos, size, method_count, old_id),
        )
        return True, old_id, True

    def _quality_at_position(
        self, element_type: bytes, element_name: str, pos: int, size: int
    ) -> int:
        with open(self.xpo_file_path, "rb") as f:
            f.seek(pos)
            chunk = f.read(min(size, 200_000))
        _, q = self._extract_element_name(element_type, chunk)
        return q

    def _extract_methods(self, chunk: bytes) -> List[str]:
        methods = SOURCE_METHOD_PATTERN.findall(chunk)
        return sorted(set(m.decode("ascii", errors="ignore") for m in methods))

    def get_statistics(self) -> dict:
        if not self.conn:
            return {}

        cursor = self.conn.cursor()
        stats: dict = {}

        cursor.execute("SELECT COUNT(*) FROM elements")
        stats["total_elements"] = cursor.fetchone()[0]

        cursor.execute(
            """
            SELECT element_type, COUNT(*)
            FROM elements
            GROUP BY element_type
            ORDER BY COUNT(*) DESC
            """
        )
        stats["by_type"] = dict(cursor.fetchall())

        cursor.execute("SELECT COUNT(*) FROM methods")
        stats["total_methods"] = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM elements WHERE method_count > 0")
        stats["elements_with_methods"] = cursor.fetchone()[0]

        return stats

    def close(self):
        if self.conn:
            self.conn.close()
            print("Соединение с базой данных закрыто")


def main():
    import sys

    xpo_file = "../AOT_cus/PrivateProject_CUS_Layer_Export.xpo"
    if len(sys.argv) > 1:
        xpo_file = sys.argv[1]

    db_file = "xpo_index.db"
    if len(sys.argv) > 2:
        db_file = sys.argv[2]

    script_dir = Path(__file__).parent
    xpo_path = (script_dir / xpo_file).resolve()
    db_path = script_dir / db_file

    print("Скрипт индексации XPO файла")
    print(f"XPO файл: {xpo_path}")
    print(f"База данных: {db_path}")
    print("-" * 60)

    indexer = XPOSQLiteIndexer(str(xpo_path), str(db_path))

    try:
        indexer.create_database()
        indexer.index_file()

        stats = indexer.get_statistics()
        print("\n" + "=" * 60)
        print("СТАТИСТИКА ИНДЕКСА:")
        print("=" * 60)
        print(f"Всего элементов: {stats.get('total_elements', 0)}")
        print(f"Всего методов: {stats.get('total_methods', 0)}")
        print(f"Элементов с методами: {stats.get('elements_with_methods', 0)}")
        print("\nПо типам:")
        for elem_type, count in sorted(
            stats.get("by_type", {}).items(), key=lambda x: x[1], reverse=True
        ):
            print(f"  {elem_type}: {count}")

        db_size_mb = db_path.stat().st_size / 1024 / 1024
        print(f"\nРазмер базы данных: {db_size_mb:.2f} MB")

    except Exception as e:
        print(f"\nОШИБКА: {e}")
        import traceback

        traceback.print_exc()
    finally:
        indexer.close()


if __name__ == "__main__":
    main()
