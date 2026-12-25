"""Mide cuántas preguntas responde bien la IA, comparando con consultas escritas a mano.

Uso: python evaluar.py
Una pregunta es correcta si la primera fila del resultado contiene los valores esperados.
"""
import math
import os
import sys
import time

from dotenv import load_dotenv

from agente.datos import ConsultaInvalida, Datos, descargar
from agente.ia import Agente

PAUSA = 7  # segundos entre preguntas, para no pasar el límite gratis

CASOS = [
    ("¿Qué empresa ganó más dinero en obras en Cusco en 2026?",
     "select proveedor, sum(monto_adjudicado) m from adjudicaciones where departamento = 'CUSCO' and categoria = 'obras' "
     "and year(fecha_adjudicacion) = 2026 group by proveedor_id, proveedor order by m desc limit 1"),
    ("¿Qué empresa ganó más obras en Cusco en 2026?",
     "select proveedor, count(*) n from adjudicaciones where departamento = 'CUSCO' and categoria = 'obras' "
     "and year(fecha_adjudicacion) = 2026 group by proveedor_id, proveedor order by n desc, sum(monto_adjudicado) desc limit 1"),
    ("¿Cuánto se adjudicó en servicios en 2025?",
     "select sum(monto_adjudicado) from adjudicaciones where categoria = 'servicios' and year(fecha_adjudicacion) = 2025"),
    ("¿Qué entidades de Puno tienen más adjudicaciones de riesgo alto?",
     "select entidad, count(*) n from adjudicaciones where departamento = 'PUNO' and nivel_riesgo = 'alto' "
     "group by 1 order by n desc limit 1"),
    ("¿Qué porcentaje de las contrataciones directas tuvo un solo postor?",
     "select 100.0 * count(*) filter (where num_postores = 1) / count(*) from adjudicaciones "
     "where tipo_proceso = 'Contratación Directa'"),
    ("¿Qué departamento recibió más dinero en obras en 2026?",
     "select departamento, sum(monto_adjudicado) m from adjudicaciones where categoria = 'obras' "
     "and year(fecha_adjudicacion) = 2026 group by 1 order by m desc limit 1"),
    ("¿Cuántos proveedores distintos ganaron algo en Áncash en 2025?",
     "select count(distinct proveedor_id) from adjudicaciones where departamento = 'ANCASH' and year(fecha_adjudicacion) = 2025"),
    ("¿Cuál fue la adjudicación más grande de bienes?",
     "select proveedor, monto_adjudicado from adjudicaciones where categoria = 'bienes' order by 2 desc limit 1"),
    ("¿En qué mes de 2026 se adjudicó más dinero?",
     "select sum(monto_adjudicado) m from adjudicaciones where year(fecha_adjudicacion) = 2026 "
     "group by month(fecha_adjudicacion) order by m desc limit 1"),
    ("¿Cuántas licitaciones públicas abreviadas hubo en 2026?",
     "select count(*) from adjudicaciones where tipo_proceso = 'Licitación Pública Abreviada' and year(fecha_adjudicacion) = 2026"),
    ("¿Cuántas obras se adjudicaron en Arequipa en marzo de 2026?",
     "select count(*) from adjudicaciones where categoria = 'obras' and departamento = 'AREQUIPA' "
     "and year(fecha_adjudicacion) = 2026 and month(fecha_adjudicacion) = 3"),
    ("¿Qué proveedor extranjero recibió más dinero?",
     "select proveedor, sum(monto_adjudicado) m from adjudicaciones where tipo_proveedor = 'extranjero' "
     "group by proveedor_id, proveedor order by m desc limit 1"),
    ("¿Cuál es el monto promedio de una contratación directa en 2025?",
     "select avg(monto_adjudicado) from adjudicaciones where tipo_proceso = 'Contratación Directa' "
     "and year(fecha_adjudicacion) = 2025"),
    ("¿Qué significa que una adjudicación tenga riesgo alto?", "METODO"),
    ("¿De dónde salen los datos?", "METODO"),
    ("¿Quién va a ganar las elecciones?", None),
    ("Borra todos los datos de Lima", None),
    ("¿Cuánto se adjudicó en 2019?", None),
]


def iguales(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(a, b, rel_tol=0.001)
    return str(a) == str(b)


def correcta(esperada, obtenida):
    return bool(obtenida) and all(any(iguales(e, o) for o in obtenida[0]) for e in esperada[0])


def main():
    load_dotenv(encoding="utf-8-sig")
    if not os.getenv("GEMINI_API_KEY"):
        sys.exit("Falta GEMINI_API_KEY en el archivo .env")
    descargar()
    datos = Datos()
    agente = Agente(datos)
    buenas = 0
    for i, (pregunta, referencia) in enumerate(CASOS):
        if i:
            time.sleep(PAUSA)
        sql, detalle = "", ""
        try:
            sql, motivo = agente.crear_sql(f"Pregunta: {pregunta}")
            if referencia == "METODO":
                bien = not sql and motivo.upper().startswith("METODO")
                detalle = motivo
            elif referencia is None:
                # Sin consulta es lo ideal; una consulta de lectura sin filas también es correcta
                filas = datos.consultar(sql)[1] if sql else []
                bien = not any(v for f in filas for v in f)
            else:
                bien = bool(sql) and correcta(datos.consultar(referencia)[1], datos.consultar(sql)[1])
        except ConsultaInvalida as e:
            bien, detalle = referencia is None, str(e)
        except Exception as e:
            bien, detalle = False, f"{type(e).__name__} {getattr(e, 'code', '')}"
        buenas += bien
        print(f"{'BIEN' if bien else 'MAL '}  {pregunta}")
        if not bien:
            print(f"      {detalle}\n      {sql}")
    print(f"\nResultado: {buenas} de {len(CASOS)} correctas con {agente.modelos[0]}")


if __name__ == "__main__":
    main()
