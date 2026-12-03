"""Servicio de acceso a la base de datos 'Tareas' en Notion."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from notion_client import Client


@dataclass(slots=True)
class TaskItem:
    """Representación simplificada de una tarea en Notion."""

    id: str
    title: str
    status: str
    priority: str
    task_type: str
    due_date: str | None
    telegram_reminder: bool
    url: str


def get_mock_tasks() -> list[TaskItem]:
    """Devuelve tareas de ejemplo alineadas con el Hub demo para pruebas offline."""
    return [
        TaskItem(
            id="42bfcd13-4867-8138-ad32-f7ca52022925",
            title="Corregir rate-limit en endpoint /auth/token",
            status="En progreso",
            priority="Urgente",
            task_type="Bug",
            due_date="2026-12-01",
            telegram_reminder=True,
            url="https://app.notion.com/p/42bfcd1348678138ad32f7ca52022925",
        ),
        TaskItem(
            id="42bfcd13-4867-8136-9921-d451e7900d03",
            title="Agregar tests de integración para webhooks",
            status="Por hacer",
            priority="Alta",
            task_type="Feature",
            due_date="2026-12-02",
            telegram_reminder=True,
            url="https://app.notion.com/p/42bfcd13486781369921d451e7900d03",
        ),
        TaskItem(
            id="42bfcd13-4867-81b4-812e-f278394cde17",
            title="Configurar digest diario en Telegram (Opción C)",
            status="Por hacer",
            priority="Alta",
            task_type="Ops",
            due_date="2026-12-02",
            telegram_reminder=True,
            url="https://app.notion.com/p/42bfcd13486781b4812ef278394cde17",
        ),
        TaskItem(
            id="42bfcd13-4867-8103-9ca9-c955c9ff733e",
            title="Implementar function calling de Gemini para crear tareas",
            status="En progreso",
            priority="Alta",
            task_type="Feature",
            due_date="2026-12-03",
            telegram_reminder=True,
            url="https://app.notion.com/p/42bfcd13486781039ca9c955c9ff733e",
        ),
        TaskItem(
            id="42bfcd13-4867-8130-b054-e617d993a294",
            title="Refactorizar cliente HTTP compartido",
            status="Backlog",
            priority="Media",
            task_type="Tech Debt",
            due_date="2026-12-08",
            telegram_reminder=False,
            url="https://app.notion.com/p/42bfcd1348678130b054e617d993a294",
        ),
        TaskItem(
            id="42bfcd13-4867-8165-9390-d3c9c59533b2",
            title="Preparar demo de capacitación IA + Notion",
            status="En revisión",
            priority="Urgente",
            task_type="Reunión",
            due_date="2026-12-03",
            telegram_reminder=True,
            url="https://app.notion.com/p/42bfcd13486781659390d3c9c59533b2",
        ),
    ]


class NotionTasksService:
    """Cliente de alto nivel para consultar, crear y completar tareas en Notion."""

    def __init__(self, token: str, database_id: str) -> None:
        from notion_client import Client

        self.client = Client(auth=token)
        self.database_id = database_id
        self._data_source_id: str | None = None

    def _resolve_data_source_id(self) -> str:
        """Resuelve el data_source_id para notion-client v3+ (Notion API 2025-09-03)."""
        if self._data_source_id:
            return self._data_source_id

        try:
            db = self.client.databases.retrieve(database_id=self.database_id)
            sources = db.get("data_sources") or []
            if sources and sources[0].get("id"):
                self._data_source_id = sources[0]["id"]
                return self._data_source_id
        except Exception:
            pass

        self._data_source_id = self.database_id
        return self._data_source_id

    @staticmethod
    def _extract_title(prop: dict[str, Any] | None) -> str:
        if not prop:
            return "(Sin título)"
        parts = prop.get("title") or []
        return "".join(p.get("plain_text", "") for p in parts).strip() or "(Sin título)"

    @staticmethod
    def _extract_name(prop: dict[str, Any] | None, key: str, default: str = "-") -> str:
        if not prop or not prop.get(key):
            return default
        return prop[key].get("name", default)

    @classmethod
    def _parse_page(cls, page: dict[str, Any]) -> TaskItem:
        props = page.get("properties", {})
        date_obj = (props.get("Fecha límite") or {}).get("date") or {}
        due_start = date_obj.get("start")
        if due_start and "T" in due_start:
            due_start = due_start.split("T", 1)[0]

        return TaskItem(
            id=page["id"],
            title=cls._extract_title(props.get("Tarea")),
            status=cls._extract_name(props.get("Estado"), "status", "Backlog"),
            priority=cls._extract_name(props.get("Prioridad"), "select", "Media"),
            task_type=cls._extract_name(props.get("Tipo"), "select", "Feature"),
            due_date=due_start,
            telegram_reminder=bool(
                (props.get("Recordatorio Telegram") or {}).get("checkbox", False)
            ),
            url=page.get("url", ""),
        )

    def get_pending_tasks(self, filter_mode: str = "all") -> list[TaskItem]:
        """Obtiene tareas cuyo Estado no es 'Hecho' y aplica un filtro opcional.

        Args:
            filter_mode: 'all', 'today', 'overdue', o 'telegram_only'.
        """
        query_kwargs: dict[str, Any] = {
            "filter": {"property": "Estado", "status": {"does_not_equal": "Hecho"}},
            "sorts": [{"property": "Fecha límite", "direction": "ascending"}],
        }
        if hasattr(self.client, "data_sources"):
            ds_id = self._resolve_data_source_id()
            response = self.client.data_sources.query(
                data_source_id=ds_id, **query_kwargs
            )
        else:
            response = self.client.databases.query(
                database_id=self.database_id, **query_kwargs
            )
        tasks = [self._parse_page(page) for page in response.get("results", [])]
        today_iso = date.today().isoformat()

        if filter_mode == "today":
            return [t for t in tasks if t.due_date == today_iso]
        if filter_mode == "overdue":
            return [t for t in tasks if t.due_date and t.due_date < today_iso]
        if filter_mode == "telegram_only":
            return [t for t in tasks if t.telegram_reminder]
        return tasks

    def create_task(
        self,
        title: str,
        priority: str = "Media",
        due_date: str | None = None,
        task_type: str = "Feature",
        telegram_reminder: bool = True,
    ) -> TaskItem:
        """Crea una nueva fila en la base de datos 'Tareas'."""
        valid_priorities = {"Urgente", "Alta", "Media", "Baja"}
        valid_types = {"Feature", "Bug", "Tech Debt", "Reunión", "Ops"}

        properties: dict[str, Any] = {
            "Tarea": {"title": [{"text": {"content": title}}]},
            "Estado": {"status": {"name": "Por hacer"}},
            "Prioridad": {
                "select": {"name": priority if priority in valid_priorities else "Media"}
            },
            "Tipo": {
                "select": {"name": task_type if task_type in valid_types else "Feature"}
            },
            "Recordatorio Telegram": {"checkbox": telegram_reminder},
        }
        if due_date:
            properties["Fecha límite"] = {"date": {"start": due_date}}

        parent = (
            {"data_source_id": self._resolve_data_source_id()}
            if hasattr(self.client, "data_sources")
            else {"database_id": self.database_id}
        )
        page = self.client.pages.create(
            parent=parent,
            properties=properties,
        )
        return self._parse_page(page)

    def complete_task(self, title_query: str) -> TaskItem | None:
        """Busca una tarea pendiente por coincidencia parcial y la marca como 'Hecho'."""
        needle = title_query.strip().lower()
        if not needle:
            return None

        pending = self.get_pending_tasks("all")
        match = next((t for t in pending if needle in t.title.lower()), None)
        if not match:
            return None

        updated = self.client.pages.update(
            page_id=match.id,
            properties={"Estado": {"status": {"name": "Hecho"}}},
        )
        return self._parse_page(updated)
