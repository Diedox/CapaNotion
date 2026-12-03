# Productividad Dev: IA + Notion + Telegram

Repositorio de demostración para la capacitación de 1 hora dirigida a desarrolladores: cómo convertir **Notion** en tu fuente de verdad operativa, usar **Antigravity (MCP)** en escritorio para gestionar tareas por lenguaje natural y conectar **Telegram** para recordatorios y consultas móviles.

---

## Arquitectura de 3 Capas

```mermaid
flowchart LR
    DEV["Desarrollador"] <-->|"Lenguaje natural (IDE / Desktop)"| AGY["Antigravity + Notion MCP"]
    AGY <-->|"Lectura / Escritura"| NOTION[("Notion DBs: Proyectos, Tareas, Minutas")]
    DEV <-->|"Chat / Alertas (Móvil)"| TG["Telegram Bot"]
    TG <-->|"Opción B: Bot + Gemini Function Calling"| NOTION
    CRON["Opción C: Antigravity /schedule o Cron"] -->|"option_c_digest.py"| NOTION
    CRON -->|"sendMessage HTTP"| TG
```

---

## Estructura del Repositorio

| Archivo | Propósito |
| :--- | :--- |
| `notion_service.py` | Cliente limpio sobre `notion-client` para listar, crear y completar tareas (`Tareas`), más datos `--mock` para demos offline. |
| `option_c_digest.py` | **Opción C (Híbrida sin servidor):** genera el resumen diario (`Vencidas`, `Para hoy`, `Próximas`) y lo envía por HTTP a Telegram. Ideal con `/schedule` o `cron`. |
| `option_b_bot.py` | **Opción B (Bot completo):** bot bidireccional con `python-telegram-bot`, **Gemini Function Calling** (`gemini-3.5-flash-lite`) y recordatorio diario con `JobQueue`. |
| `seed_dates.py` | Script opcional para poblar `Fecha límite` y `Recordatorio Telegram` en las 7 tareas semilla del Hub demo. |

---

## Requisitos Previos

1. **Notion Internal Integration:**
   - Crea una integración en [Notion Developers](https://www.notion.so/profile/integrations) y copia el token (`NOTION_TOKEN`).
   - Abre la base de datos **Tareas** (o la página padre `Dev Productivity Hub — Demo IA + Notion`) → menú `...` → **Connections** → conecta tu integración.
2. **Bot de Telegram:**
   - Habla con `@BotFather` en Telegram → `/newbot` → copia el `TELEGRAM_BOT_TOKEN`.
   - Obtén tu `TELEGRAM_CHAT_ID` escribiéndole a `@userinfobot` (o usando `/start` en el bot).
3. **Gemini API Key (para Opción B):**
   - Genera una API key en [Google AI Studio](https://aistudio.google.com/apikey).

---

## Instalación Rápida

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edita `.env` con tus credenciales (`NOTION_TASKS_DB_ID` ya viene prellenado con el ID de la base `Tareas` del Hub demo).

Opcional: completa las fechas límite y checkboxes en las 7 tareas de ejemplo:

```powershell
python seed_dates.py
```

---

## Cómo Probar las Demos

### Opción C: Digest Híbrido (Sin Bot 24/7)

Prueba offline inmediata (sin tokens):

```powershell
python option_c_digest.py --dry-run --mock
```

Ejecución real contra Notion + envío a Telegram:

```powershell
python option_c_digest.py
```

**Integración con Antigravity `/schedule`:**
En Antigravity puedes usar el comando `/schedule` para programar un trabajo recurrente que ejecute `python option_c_digest.py` cada mañana (por ejemplo `30 8 * * 1-5`) o pedirle directamente a Antigravity que consulte tu Notion y mande el resumen a Telegram.

### Opción B: Bot Bidireccional (Telegram + Gemini + Notion)

```powershell
python option_b_bot.py
```

Una vez iniciado, prueba enviarle en Telegram:
- `/start`
- `/pendientes`
- *"Agrega 'Revisar logs de Redis' con prioridad Urgente para mañana"*
- *"¿Qué tareas tengo pendientes de API v2?"*
- *"Marca como hecha la tarea de webhooks"*

---

## Buenas Prácticas de Seguridad para Equipos

- Da acceso a la integración de Notion **solo** al Hub o bases de datos necesarias (principio de mínimo privilegio).
- Configura `TELEGRAM_CHAT_ID` en `option_b_bot.py` para restringir quién puede consultar o modificar tu Notion desde Telegram.
- Nunca subas `.env` al repositorio (`.gitignore`).
