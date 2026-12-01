"""Titik masuk Vercel: fungsi serverless Python yang memakai Handler dari app.py.

vercel.json mengarahkan semua jalur (/, /api/data, /api/rencana, /health, berkas statis) ke sini.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import Handler  # noqa: E402


class handler(Handler):  # noqa: N801  (Vercel mencari kelas bernama `handler` di tingkat atas)
    pass
