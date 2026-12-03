"""Opción B: Bot bidireccional de Telegram conectado a Notion y Gemini.

Permite:
- Consultar pendientes en lenguaje natural o con /pendientes y /hoy.
- Crear y completar tareas en Notion usando Gemini Function Calling.
- Enviar un recordatorio diario automático mediante JobQueue.
"""

from __future__ import annotations

import logging
import os
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv
from google import genai
from google.genai import types
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from notion_service import NotionTasksService
from option_c_digest import format_digest_html

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("notion_telegram_bot")


def _load_tz(tz_name: str):
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        logger.warning("Zona horaria %s no encontrada; usando UTC-5.", tz_name)
        return timezone(timedelta(hours=-5))


def _parse_digest_time(raw_time: str, tz) -> time:
    try:
        hour_str, min_str = raw_time.strip().split(":", 1)
        return time(hour=int(hour_str), minute=int(min_str), tzinfo=tz)
    except ValueError:
        return time(hour=8, minute=30, tzinfo=tz)


class NotionAssistantBot:
    """Orquesta las herramientas de Notion para Gemini y los handlers de Telegram."""

    def __init__(
        self,
        notion_service: NotionTasksService,
        gemini_client: genai.Client,
        allowed_chat_id: str | None = None,
    ) -> None:
        self.notion = notion_service
        self.gemini = gemini_client
        self.allowed_chat_id = allowed_chat_id.strip() if allowed_chat_id else None
        self._tools = self._build_tools()

    def _is_authorized(self, update: Update) -> bool:
        if not self.allowed_chat_id or not update.effective_chat:
            return True
        return str(update.effective_chat.id) == self.allowed_chat_id

    # --- Herramientas expuestas a Gemini (Function Calling) ---

    def _build_tools(self) -> list:
        """Devuelve funciones puras (no bound methods) para evitar deepcopy de clientes HTTP."""
        notion = self.notion

        def list_pending_tasks(filter_mode: str = "all") -> dict:
            """Lista las tareas pendientes desde Notion.

            Args:
                filter_mode: 'all' (todas las pendientes), 'today' (vencen hoy),
                    'overdue' (vencidas antes de hoy) o 'telegram_only' (marcadas para alerta).
            """
            tasks = notion.get_pending_tasks(filter_mode=filter_mode)
            return {
                "count": len(tasks),
                "tasks": [
                    {
                        "title": t.title,
                        "status": t.status,
                        "priority": t.priority,
                        "type": t.task_type,
                        "due_date": t.due_date,
                        "url": t.url,
                    }
                    for t in tasks
                ],
            }

        def create_task(
            title: str,
            priority: str = "Media",
            due_date: str = "",
            task_type: str = "Feature",
        ) -> dict:
            """Crea una nueva tarea en Notion.

            Args:
                title: Nombre claro de la tarea técnica.
                priority: Una de 'Urgente', 'Alta', 'Media', 'Baja'.
                due_date: Fecha límite en formato YYYY-MM-DD, o cadena vacía si no se especificó.
                task_type: Uno de 'Feature', 'Bug', 'Tech Debt', 'Reunión', 'Ops'.
            """
            created = notion.create_task(
                title=title,
                priority=priority,
                due_date=due_date or None,
                task_type=task_type,
                telegram_reminder=True,
            )
            return {
                "created": True,
                "title": created.title,
                "priority": created.priority,
                "due_date": created.due_date,
                "url": created.url,
            }

        def complete_task(title_query: str) -> dict:
            """Marca como 'Hecho' una tarea pendiente en Notion buscando por título parcial.

            Args:
                title_query: Texto o palabra clave del título de la tarea a completar.
            """
            completed = notion.complete_task(title_query)
            if not completed:
                return {
                    "completed": False,
                    "reason": f"No encontré tarea pendiente con '{title_query}'.",
                }
            return {"completed": True, "title": completed.title, "url": completed.url}

        return [list_pending_tasks, create_task, complete_task]

    # --- Handlers de Telegram ---

    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._is_authorized(update):
            return
        chat_id = update.effective_chat.id if update.effective_chat else "?"
        await update.message.reply_text(
            "🤖 *Asistente Dev Notion + Gemini listo*\n\n"
            f"Tu `CHAT_ID` es: `{chat_id}`\n\n"
            "Comandos rápidos:\n"
            "• /pendientes — Resumen de tareas activas\n"
            "• /hoy — Tareas que vencen hoy\n"
            "• /digest — Vista previa del recordatorio diario\n\n"
            "O escríbeme en lenguaje natural:\n"
            "• _\"Agrega revisar PR de auth con prioridad Alta para mañana\"_\n"
            "• _\"¿Qué tengo vencido?\"_\n"
            "• _\"Marca como hecha la tarea de webhooks\"_",
            parse_mode=ParseMode.MARKDOWN,
        )

    async def cmd_pendientes(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._is_authorized(update):
            return
        tasks = self.notion.get_pending_tasks("all")
        await update.message.reply_text(
            format_digest_html(tasks),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )

    async def cmd_hoy(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._is_authorized(update):
            return
        tasks = self.notion.get_pending_tasks("today")
        await update.message.reply_text(
            format_digest_html(tasks),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )

    async def cmd_digest(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._is_authorized(update):
            return
        tasks = self.notion.get_pending_tasks("telegram_only")
        await update.message.reply_text(
            format_digest_html(tasks),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )

    async def handle_natural_language(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not self._is_authorized(update) or not update.message or not update.message.text:
            return

        user_text = update.message.text.strip()
        today_iso = date.today().isoformat()
        system_instruction = (
            "Eres un asistente de productividad para desarrolladores conectado a Notion. "
            f"La fecha actual es {today_iso}. "
            "Usa tus herramientas para consultar, crear o completar tareas en Notion. "
            "Responde siempre en español, de forma concisa y clara para Telegram."
        )

        try:
            model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
            response = self.gemini.models.generate_content(
                model=model_name,
                contents=user_text,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    tools=self._tools,
                ),
            )
            reply = response.text or "Listo, operación procesada en Notion."
        except Exception as exc:
            logger.exception("Error procesando mensaje con Gemini/Notion")
            reply = f"⚠️ Ocurrió un error al consultar Gemini/Notion: {exc}"

        await update.message.reply_text(reply, disable_web_page_preview=True)

    async def scheduled_daily_digest(self, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self.allowed_chat_id:
            return
        tasks = self.notion.get_pending_tasks("telegram_only")
        await context.bot.send_message(
            chat_id=self.allowed_chat_id,
            text=format_digest_html(tasks),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )


def main() -> None:
    load_dotenv()

    notion_token = os.getenv("NOTION_TOKEN", "").strip()
    notion_db_id = os.getenv("NOTION_TASKS_DB_ID", "").strip()
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip() or None
    digest_time_raw = os.getenv("DIGEST_TIME", "08:30")
    tz_name = os.getenv("TIMEZONE", "America/Lima")

    missing = [
        name
        for name, val in [
            ("NOTION_TOKEN", notion_token),
            ("NOTION_TASKS_DB_ID", notion_db_id),
            ("TELEGRAM_BOT_TOKEN", bot_token),
            ("GEMINI_API_KEY", gemini_key),
        ]
        if not val
    ]
    if missing:
        raise SystemExit(f"Faltan variables obligatorias en .env: {', '.join(missing)}")

    notion_service = NotionTasksService(notion_token, notion_db_id)
    gemini_client = genai.Client(api_key=gemini_key)
    assistant = NotionAssistantBot(notion_service, gemini_client, allowed_chat_id=chat_id)

    app = Application.builder().token(bot_token).build()
    app.add_handler(CommandHandler("start", assistant.cmd_start))
    app.add_handler(CommandHandler("pendientes", assistant.cmd_pendientes))
    app.add_handler(CommandHandler("hoy", assistant.cmd_hoy))
    app.add_handler(CommandHandler("digest", assistant.cmd_digest))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, assistant.handle_natural_language)
    )

    if chat_id and app.job_queue:
        tz = _load_tz(tz_name)
        run_at = _parse_digest_time(digest_time_raw, tz)
        app.job_queue.run_daily(assistant.scheduled_daily_digest, time=run_at)
        logger.info("Recordatorio diario programado a las %s (%s).", run_at, tz_name)

    logger.info("Bot de Telegram iniciado en modo polling...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
