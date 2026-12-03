"""Completa fechas límite y checkbox de Telegram en las tareas semilla de Notion.

Útil si deseas poblar las columnas 'Fecha límite' y 'Recordatorio Telegram'
con un solo comando después de configurar NOTION_TOKEN en .env.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from notion_client import Client

SEED_UPDATES = [
    ("42bfcd13-4867-8138-ad32-f7ca52022925", "2026-12-01", True),
    ("42bfcd13-4867-8136-9921-d451e7900d03", "2026-12-02", True),
    ("42bfcd13-4867-81b4-812e-f278394cde17", "2026-12-02", True),
    ("42bfcd13-4867-8103-9ca9-c955c9ff733e", "2026-12-03", True),
    ("42bfcd13-4867-8130-b054-e617d993a294", "2026-12-08", False),
    ("42bfcd13-4867-8165-9390-d3c9c59533b2", "2026-12-03", True),
    ("42bfcd13-4867-81c0-858b-ed2442268cbe", "2026-11-30", False),
]


def main() -> None:
    load_dotenv()
    token = os.getenv("NOTION_TOKEN", "").strip()
    if not token:
        raise SystemExit("Configura NOTION_TOKEN en .env antes de ejecutar seed_dates.py.")

    client = Client(auth=token)
    for page_id, due_date, telegram_flag in SEED_UPDATES:
        client.pages.update(
            page_id=page_id,
            properties={
                "Fecha límite": {"date": {"start": due_date}},
                "Recordatorio Telegram": {"checkbox": telegram_flag},
            },
        )
        print(f"Actualizada tarea {page_id} -> fecha={due_date}, telegram={telegram_flag}")


if __name__ == "__main__":
    main()
