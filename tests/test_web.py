"""Pruebas del chat web y del webhook, sin internet."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import tornado.testing
import tornado.web

from agente.ia import Respuesta
from agente.web import ORIGEN, rutas
from bot import MAX_POR_MINUTO, Bot, Limite, Telegram


class TestWeb(tornado.testing.AsyncHTTPTestCase):
    def get_app(self):
        self.responder = lambda p: Respuesta(f"eco {p}", "select 1")
        self.bot = Bot(SimpleNamespace(responder=lambda p: self.responder(p)))
        self.cola = AsyncMock()
        telegram = SimpleNamespace(bot=None, update_queue=self.cola)
        return tornado.web.Application([(r"/telegram", Telegram, {"app": telegram, "secreto": "clave"}), *rutas(self.bot)])

    def enviar(self, cuerpo, origen=ORIGEN, ip="1.1.1.1"):
        r = self.fetch("/chat", method="POST", body=json.dumps(cuerpo), headers={"Origin": origen, "CF-Connecting-IP": ip})
        return r.code, json.loads(r.body)

    def test_responde_con_texto_y_consulta(self):
        assert self.enviar({"pregunta": " hola "}) == (200, {"texto": "eco hola", "sql": "select 1"})

    def test_solo_acepta_la_pagina_del_proyecto(self):
        assert self.enviar({"pregunta": "hola"}, origen="https://otra.com")[0] == 403
        r = self.fetch("/chat", method="OPTIONS")
        assert r.code == 204 and r.headers["Access-Control-Allow-Origin"] == ORIGEN

    def test_rechaza_peticiones_invalidas(self):
        for cuerpo in ({}, [], {"pregunta": 5}, {"pregunta": " "}, {"pregunta": "x" * 501}):
            assert self.enviar(cuerpo)[0] == 400

    def test_limite_por_visitante(self):
        for _ in range(MAX_POR_MINUTO):
            assert self.enviar({"pregunta": "a"})[0] == 200
        assert self.enviar({"pregunta": "a"})[0] == 429
        assert self.enviar({"pregunta": "a"}, ip="2.2.2.2")[0] == 200

    def test_limite_entre_todos(self):
        self.bot.limite_web = Limite(por_minuto=1, por_dia=1)
        assert self.enviar({"pregunta": "a"})[0] == 200
        assert self.enviar({"pregunta": "a"}, ip="2.2.2.2")[0] == 429

    def test_un_fallo_no_muestra_detalles(self):
        def falla(p):
            raise RuntimeError("secreto")
        self.responder = falla
        codigo, cuerpo = self.enviar({"pregunta": "a"})
        assert codigo == 503 and "secreto" not in cuerpo["error"]

    def test_salud(self):
        assert self.fetch("/salud").code == 200

    def test_telegram_exige_la_clave(self):
        cuerpo = json.dumps({"update_id": 1})
        assert self.fetch("/telegram", method="POST", body=cuerpo).code == 403
        assert self.cola.put.await_count == 0
        r = self.fetch("/telegram", method="POST", body=cuerpo, headers={"X-Telegram-Bot-Api-Secret-Token": "clave"})
        assert r.code == 200 and self.cola.put.await_count == 1
