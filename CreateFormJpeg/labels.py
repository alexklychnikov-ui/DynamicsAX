from __future__ import annotations

import re
from pathlib import Path

# любой префикс лейбла AX: @SYS123, @MIK6566, @KOR1, ...
_LABEL_RE = re.compile(r"^@([A-Za-z]+)(\d+)\s+(.*)\s*$")


class LabelStore:
    """
    Раздача подписей из AOT_cus/*.ald (ru).
    Формат строки: @MIK6566 Текст лейбла
    Следующие строки без @ — help/comment, игнорируем для title.
    Перечитывает файлы, если mtime изменился.
    """

    def __init__(self, ald_dir: Path | None = None):
        root = Path(__file__).resolve().parent.parent
        self.ald_dir = ald_dir or (root / "AOT_cus")
        self._map: dict[str, str] = {}
        self._mtimes: dict[str, float] = {}

    def _ald_files(self) -> list[Path]:
        if not self.ald_dir.exists():
            return []
        # Windows: *.ald и *.ALD — один и тот же файл
        seen: set[str] = set()
        out: list[Path] = []
        for p in sorted(self.ald_dir.glob("*.ald")) + sorted(self.ald_dir.glob("*.ALD")):
            key = str(p.resolve()).lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(p)
        return out

    def _needs_reload(self) -> bool:
        files = self._ald_files()
        if not files and not self._map:
            return False
        current = {str(p): p.stat().st_mtime for p in files}
        return current != self._mtimes

    def reload(self) -> None:
        mapping: dict[str, str] = {}
        mtimes: dict[str, float] = {}
        for path in self._ald_files():
            mtimes[str(path)] = path.stat().st_mtime
            # ALD из AX обычно cp1251
            raw = path.read_bytes()
            for enc in ("cp1251", "utf-8-sig", "utf-8"):
                try:
                    text = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    text = raw.decode("cp1251", errors="replace")
            for line in text.splitlines():
                m = _LABEL_RE.match(line)
                if not m:
                    continue
                prefix, num, value = m.group(1).upper(), m.group(2), m.group(3).strip()
                if not value:
                    continue
                key = f"@{prefix}{num}"
                # первое непустое значение побеждает (основной файл раньше по glob — ок)
                mapping.setdefault(key, value)
                # также без учёта регистра префикса уже upper
        self._map = mapping
        self._mtimes = mtimes

    def ensure_loaded(self) -> None:
        if self._needs_reload() or not self._mtimes:
            self.reload()

    def get(self, label_id: str, default: str = "") -> str:
        if not label_id:
            return default
        self.ensure_loaded()
        key = label_id.strip()
        if not key.startswith("@"):
            key = "@" + key
        # нормализуем @mik6566 → @MIK6566
        m = re.match(r"^@([A-Za-z]+)(\d+)$", key)
        if m:
            key = f"@{m.group(1).upper()}{m.group(2)}"
        return self._map.get(key, default)

    def resolve(self, value: str, fallback: str = "") -> str:
        """Если value = @MIK123 — вернуть текст; иначе value как есть."""
        if not value:
            return fallback
        if value.startswith("@"):
            return self.get(value, fallback or value)
        return value

    @property
    def count(self) -> int:
        self.ensure_loaded()
        return len(self._map)


_STORE: LabelStore | None = None


def label_store() -> LabelStore:
    global _STORE
    if _STORE is None:
        _STORE = LabelStore()
    return _STORE
