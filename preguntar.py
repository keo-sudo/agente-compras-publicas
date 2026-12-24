"""Haz preguntas desde la terminal: python preguntar.py"""
import logging
import os
import sys
import time

from dotenv import load_dotenv

from agente.datos import Datos, descargar
from agente.ia import Agente, explicar_error


def main():
    logging.basicConfig(format="  %(message)s")
    logging.getLogger("agente").setLevel(logging.INFO)
    load_dotenv(encoding="utf-8-sig")
    if not os.getenv("GEMINI_API_KEY"):
        sys.exit("Falta GEMINI_API_KEY en el archivo .env")
    print("Preparando los datos...")
    descargar()
    datos = Datos()
    agente = Agente(datos)
    print(f"Listo. Datos actualizados al {datos.fecha}. Escribe 'salir' para terminar.")
    while True:
        try:
            pregunta = input("\nPregunta: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if pregunta.lower() == "salir":
            break
        if not pregunta:
            continue
        print("Pensando...")
        inicio = time.time()
        try:
            r = agente.responder(pregunta)
        except Exception as e:
            print(f"\n{explicar_error(e)} ({type(e).__name__} {getattr(e, 'code', '')})")
            continue
        print(f"\n{r.texto}\n\n({time.time() - inicio:.0f} s)")
        if r.sql:
            print(f"\n--- Consulta usada ({len(r.filas)} filas) ---\n{r.sql}")


if __name__ == "__main__":
    main()
