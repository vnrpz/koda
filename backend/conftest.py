"""Робить пакет ``app`` імпортовним під час тестів (корінь — каталог backend)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
