"""Pruebas del bot sin conectarse a Telegram."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from google.genai import errors

from agente.ia import Respuesta
from bot import MAX_MENSAJE, Bot, Limite


def test_limite_por_minuto_y_por_dia():
    hora = [0]
    limite = Limite(por_minuto=2, por_dia=3, reloj=lambda: hora[0])
    assert limite.revisar(1) is None and limite.revisar(1) is None
    assert "rápido" in limite.revisar(1)
    assert limite.revisar(2) is None  # otro usuario no se ve afectado
    hora[0] = 60
    assert limite.revisar(1) is None
    hora[0] = 200
    assert "hoy" in limite.revisar(1)
    hora[0] = 90_000
    assert limite.revisar(1) is None


def preguntar(responder):
    async def correr():
        mensaje = SimpleNamespace(text="hola", reply_text=AsyncMock(return_value=SimpleNamespace(message_id=7)))
        update = SimpleNamespace(effective_user=SimpleNamespace(id=1), effective_chat=SimpleNamespace(id=1), message=mensaje)
        context = SimpleNamespace(bot=AsyncMock(), chat_data={})
        await Bot(SimpleNamespace(responder=responder)).pregunta(update, context)
        return mensaje.reply_text.call_args, context.chat_data
    return asyncio.run(correr())


def test_responde_y_guarda_la_consulta():
    llamada, chat = preguntar(lambda p: Respuesta("x" * 9000, "select 1"))
    assert len(llamada.args[0]) == MAX_MENSAJE and llamada.kwargs["reply_markup"]
    assert chat["consultas"] == {7: "select 1"}


def test_un_fallo_de_la_ia_no_muestra_detalles():
    def falla(p):
        raise errors.APIError(503, {"error": {"message": "secreto"}})
    llamada, _ = preguntar(falla)
    assert "saturada" in llamada.args[0] and "secreto" not in llamada.args[0]
