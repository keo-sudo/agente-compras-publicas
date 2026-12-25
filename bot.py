"""Bot de Telegram: python bot.py (Ctrl+C para detenerlo)

En la laptop pregunta a Telegram si hay mensajes (polling). En Render, donde existe
RENDER_EXTERNAL_URL, Telegram le envía los mensajes (webhook) y lo despierta si está dormido.
"""
import asyncio
import hashlib
import logging
import os
import sys
import time
from collections import defaultdict, deque

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from agente.datos import HORAS_VIGENCIA, Datos, descargar
from agente.ia import Agente, explicar_error

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
for nombre in ("httpx", "httpx2", "google_genai", "telegram", "tornado.access"):
    logging.getLogger(nombre).setLevel(logging.WARNING)  # httpx escribiría el token en la terminal
log = logging.getLogger("bot")

MAX_POR_MINUTO = 5
MAX_POR_DIA = 40
MAX_SIMULTANEAS = 3
MAX_MENSAJE = 4000

BIENVENIDA = """Hola. Respondo preguntas sobre las compras públicas del Perú con datos abiertos del SEACE, desde enero de 2025 hasta el {fecha}.

Prueba con:
• ¿Qué empresa ganó más obras en Cusco en 2026?
• ¿Cuánto se adjudicó en servicios en 2025?
• ¿Qué entidades de Puno tienen más adjudicaciones de riesgo alto?
• ¿Qué significa riesgo alto?

La IA puede equivocarse: revisa la consulta con el botón "Ver consulta". Las alertas de riesgo son señales para revisar, no acusaciones.

No escribas datos personales: tu pregunta se envía a Gemini, de Google.

Dashboard: https://keo-sudo.github.io/quien-le-vende-al-estado/"""


class Limite:
    """Cupo por usuario, para que nadie agote el plan gratis."""

    def __init__(self, por_minuto=MAX_POR_MINUTO, por_dia=MAX_POR_DIA, reloj=time.time):
        self.por_minuto, self.por_dia, self.reloj = por_minuto, por_dia, reloj
        self.usos = defaultdict(deque)

    def revisar(self, usuario):
        """Devuelve None si puede preguntar, o el aviso si llegó al límite."""
        ahora, usos = self.reloj(), self.usos[usuario]
        while usos and ahora - usos[0] >= 86_400:
            usos.popleft()
        if len(usos) >= self.por_dia:
            return "Llegaste al límite de preguntas de hoy. Vuelve mañana."
        if sum(ahora - u < 60 for u in usos) >= self.por_minuto:
            return "Vas muy rápido. Espera un minuto y vuelve a preguntar."
        usos.append(ahora)
        return None


class Bot:
    def __init__(self, agente):
        self.agente = agente
        self.limite = Limite()
        self.cupo = asyncio.Semaphore(MAX_SIMULTANEAS)
        self.cargado = time.time()

    async def inicio(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        await update.message.reply_text(BIENVENIDA.format(fecha=self.agente.datos.fecha))

    async def refrescar(self):
        """Una vez al día vuelve a bajar los datos publicados."""
        if time.time() - self.cargado < HORAS_VIGENCIA * 3600:
            return
        self.cargado = time.time()
        try:
            await asyncio.to_thread(descargar)
            self.agente.datos = await asyncio.to_thread(Datos)
            log.info("Datos actualizados al %s", self.agente.datos.fecha)
        except Exception as e:
            log.warning("No se pudieron actualizar los datos: %s", type(e).__name__)

    async def pregunta(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        aviso = self.limite.revisar(update.effective_user.id)
        if aviso:
            await update.message.reply_text(aviso)
            return
        escribiendo = asyncio.create_task(self._escribiendo(context, update.effective_chat.id))
        inicio = time.time()
        try:
            async with self.cupo:
                await self.refrescar()
                r = await asyncio.to_thread(self.agente.responder, update.message.text)
            log.info("Respondida en %.0f s", time.time() - inicio)
        except Exception as e:
            log.warning("Fallo: %s %s", type(e).__name__, getattr(e, "code", ""))
            await update.message.reply_text(explicar_error(e))
            return
        finally:
            escribiendo.cancel()
        boton = InlineKeyboardMarkup([[InlineKeyboardButton("Ver consulta", callback_data="sql")]]) if r.sql else None
        enviado = await update.message.reply_text(r.texto[:MAX_MENSAJE], reply_markup=boton)
        if r.sql:
            consultas = context.chat_data.setdefault("consultas", {})
            consultas[enviado.message_id] = r.sql
            while len(consultas) > 20:
                consultas.pop(next(iter(consultas)))

    async def ver_consulta(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        await update.callback_query.answer()
        sql = context.chat_data.get("consultas", {}).get(update.callback_query.message.message_id)
        texto = f"Consulta SQL usada:\n\n{sql}" if sql else "Esa consulta ya no está guardada. Vuelve a preguntar."
        await context.bot.send_message(update.effective_chat.id, texto[:MAX_MENSAJE])

    @staticmethod
    async def _escribiendo(context, chat):
        try:
            while True:
                await context.bot.send_chat_action(chat, ChatAction.TYPING)
                await asyncio.sleep(4)
        except Exception as e:  # el indicador es decorativo: si falla, no afecta la respuesta
            log.debug("Sin indicador: %s", type(e).__name__)


async def error(update, context: ContextTypes.DEFAULT_TYPE):
    log.warning("Error de Telegram: %s", type(context.error).__name__)


def crear(token, agente):
    bot = Bot(agente)
    app = Application.builder().token(token).concurrent_updates(True).build()
    privado = filters.ChatType.PRIVATE
    app.add_handler(CommandHandler(["start", "ayuda", "help"], bot.inicio, filters=privado))
    app.add_handler(MessageHandler(privado & filters.TEXT & ~filters.COMMAND & filters.UpdateType.MESSAGE, bot.pregunta))
    app.add_handler(CallbackQueryHandler(bot.ver_consulta, pattern="^sql$"))
    app.add_error_handler(error)
    return app


def main():
    load_dotenv(encoding="utf-8-sig")
    for clave in ("GEMINI_API_KEY", "TELEGRAM_TOKEN"):
        if not os.getenv(clave):
            sys.exit(f"Falta {clave} en el archivo .env")
    log.info("Preparando los datos...")
    descargar()
    agente = Agente(Datos())
    log.info("Bot encendido con datos al %s. Ctrl+C para detenerlo.", agente.datos.fecha)
    token = os.environ["TELEGRAM_TOKEN"].strip()
    app, tipos = crear(token, agente), ["message", "callback_query"]
    url = os.getenv("RENDER_EXTERNAL_URL")
    if not url:
        app.run_polling(allowed_updates=tipos)
        return
    # Telegram repite esta clave en cada envío: sin ella, el bot rechaza la petición
    secreto = hashlib.sha256(f"webhook:{token}".encode()).hexdigest()
    app.run_webhook(listen="0.0.0.0", port=int(os.getenv("PORT", "10000")), url_path="telegram",
                    webhook_url=f"{url}/telegram", secret_token=secreto, allowed_updates=tipos)


if __name__ == "__main__":
    main()
