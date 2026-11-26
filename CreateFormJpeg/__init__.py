"""Генерация JPEG/PNG-макетов форм AX по DESIGN из XPO + AOT/ALD."""

from .aot_catalog import AotCatalog, default_aot
from .labels import LabelStore, label_store
from .pipeline import generate_form_image

__all__ = [
    "AotCatalog",
    "LabelStore",
    "default_aot",
    "generate_form_image",
    "label_store",
]
