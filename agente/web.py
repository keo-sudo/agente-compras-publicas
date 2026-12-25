"""Chat de la página web: recibe una pregunta por POST /chat y devuelve la respuesta en JSON."""
import json
import logging
import os

import tornado.web

from agente.ia import MAX_PREGUNTA, explicar_error

log = logging.getLogger("web")

ORIGEN = "https://keo-sudo.github.io"
MAX_POR_DIA_WEB = 150  # entre todos los visitantes, para no dejar sin cupo al bot de Telegram


class Base(tornado.web.RequestHandler):
    def initialize(self, bot=None):
        self.bot = bot

    def set_default_headers(self):
        # Solo la página del proyecto puede leer las respuestas desde un navegador
        self.set_header("Access-Control-Allow-Origin", os.getenv("ORIGEN_WEB") or ORIGEN)
        self.set_header("Vary", "Origin")
        self.set_header("Cache-Control", "no-store")

    def options(self):
        self.set_header("Access-Control-Allow-Methods", "GET, POST")
        self.set_header("Access-Control-Allow-Headers", "Content-Type")
        self.set_header("Access-Control-Max-Age", "3600")
        self.set_status(204)

    def write_error(self, status_code, **_):
        self.finish({"error": "No se pudo procesar la petición."})


class Salud(Base):
    """La página la llama al abrirse, para despertar el servidor antes de la primera pregunta."""

    def get(self):
        self.write({"ok": True})


class Chat(Base):
    def visitante(self):
        h = self.request.headers
        reenviada = h.get("X-Forwarded-For", "").split(",")[0].strip()
        return "web:" + (h.get("CF-Connecting-IP") or reenviada or self.request.remote_ip)

    def fallar(self, estado, mensaje):
        self.set_status(estado)
        self.finish({"error": mensaje})

    async def post(self):
        if self.request.headers.get("Origin") != (os.getenv("ORIGEN_WEB") or ORIGEN):
            return self.fallar(403, "Este chat solo funciona desde la página del proyecto.")
        try:
            pregunta = json.loads(self.request.body)["pregunta"]
            if not isinstance(pregunta, str):
                raise TypeError
        except (ValueError, KeyError, TypeError):
            return self.fallar(400, "La petición no es válida.")
        pregunta = pregunta.strip()
        if not pregunta or len(pregunta) > MAX_PREGUNTA:
            return self.fallar(400, f"Escribe una pregunta de hasta {MAX_PREGUNTA} caracteres.")
        aviso = self.bot.limite.revisar(self.visitante())
        if aviso:
            return self.fallar(429, aviso)
        if self.bot.limite_web.revisar("todos"):
            return self.fallar(429, "El chat llegó a su límite de preguntas de hoy. Vuelve mañana.")
        try:
            r = await self.bot.consultar(pregunta)
        except Exception as e:
            log.warning("Fallo: %s %s", type(e).__name__, getattr(e, "code", ""))
            return self.fallar(503, explicar_error(e))
        self.finish({"texto": r.texto, "sql": r.sql})


def rutas(bot):
    return [(r"/salud", Salud), (r"/chat", Chat, {"bot": bot})]
