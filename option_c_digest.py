"""Opción C: Script híbrido para enviar el resumen diario de Notion a Telegram.

Pensado para ejecutarse vía Antigravity `/schedule`, cron en Linux/macOS,
Programador de tareas de Windows o GitHub Actions sin mantener un bot 24/7.
"""

from __future__ import annotations

import argparse
import html
import os
from datetime import date

from notion_service import NotionTasksService, TaskItem, get_mock_tasks


def format_digest_html(tasks: list[TaskItem], reference_date: str | None = None) -> str:
    """Agrupa tareas pendientes en vencidas, para hoy y próximas en formato HTML."""
    today_iso = reference_date or date.today().isoformat()
    overdue: list[TaskItem] = []
    due_today: list[TaskItem] = []
    upcoming: list[TaskItem] = []

    for task in tasks:
        if task.due_date and task.due_date < today_iso:
            overdue.append(task)
        elif task.due_date == today_iso:
            due_today.append(task)
        else:
            upcoming.append(task)

    def render_section(header: str, items: list[TaskItem]) -> list[str]:
        if not items:
            return []
        lines = [f"<b>{header} ({len(items)})</b>"]
        for item in items:
            due = f" · <code>{html.escape(item.due_date)}</code>" if item.due_date else ""
            title = html.escape(item.title)
            priority = html.escape(item.priority)
            status = html.escape(item.status)
            if item.url:
                lines.append(
                    f"• <a href=\"{html.escape(item.url)}\">{title}</a> "
                    f"[{priority} | {status}]{due}"
                )
            else:
                lines.append(f"• {title} [{priority} | {status}]{due}")
        lines.append("")
        return lines

    sections = [
        f"☀️ <b>Resumen Diario de Notion</b> (<code>{today_iso}</code>)\n",
        *render_section("🔴 Vencidas", overdue),
        *render_section("📅 Para hoy", due_today),
        *render_section("🚀 Próximas / En progreso", upcoming),
    ]

    if not (overdue or due_today or upcoming):
        sections.append("✅ ¡No tienes tareas pendientes en Notion!")

    return "\n".join(sections).strip()


def send_telegram_message(bot_token: str, chat_id: str, html_text: str) -> None:
    """Envía un mensaje HTML usando la API HTTP estándar de Telegram."""
    import requests

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    response = requests.post(
        url,
        json={
            "chat_id": chat_id,
            "text": html_text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=15,
    )
    response.raise_for_status()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Envía un digest diario de tareas pendientes de Notion a Telegram."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Imprime el mensaje en consola sin enviarlo a Telegram.",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Usa tareas de prueba locales en lugar de consultar Notion.",
    )
    parser.add_argument(
        "--all-tasks",
        action="store_true",
        help="Incluye todas las tareas pendientes aunque no tengan 'Recordatorio Telegram'.",
    )
    args = parser.parse_args()

    if not (args.mock and args.dry_run):
        from dotenv import load_dotenv

        load_dotenv()

    if args.mock:
        tasks = get_mock_tasks()
        if not args.all_tasks:
            tasks = [t for t in tasks if t.telegram_reminder]
    else:
        notion_token = os.getenv("NOTION_TOKEN", "").strip()
        notion_db_id = os.getenv("NOTION_TASKS_DB_ID", "").strip()
        if not notion_token or not notion_db_id:
            raise SystemExit(
                "Faltan NOTION_TOKEN o NOTION_TASKS_DB_ID en .env (usa --mock para demo offline)."
            )
        service = NotionTasksService(notion_token, notion_db_id)
        mode = "all" if args.all_tasks else "telegram_only"
        tasks = service.get_pending_tasks(filter_mode=mode)

    message = format_digest_html(tasks)

    if args.dry_run:
        print("=== DRY RUN: MENSAJE PARA TELEGRAM ===\n")
        print(message)
        return

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        raise SystemExit(
            "Faltan TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID en .env (usa --dry-run para previsualizar)."
        )

    send_telegram_message(bot_token, chat_id, message)
    print(f"Digest enviado correctamente al chat {chat_id} ({len(tasks)} tareas).")


if __name__ == "__main__":
    main()
