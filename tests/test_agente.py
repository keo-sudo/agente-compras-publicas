"""Pruebas sin internet ni claves: usan datos pequeños y una IA simulada."""
import json
import time
from types import SimpleNamespace

import duckdb
import pytest
from google.genai import errors

from agente.datos import MAX_FILAS, ConsultaInvalida, Datos, validar
from agente.ia import INSTRUCCIONES_METODO, Agente


@pytest.fixture(scope="module")
def datos(tmp_path_factory):
    c = tmp_path_factory.mktemp("datos")
    tablas = {
        "dim_proveedor": """select 'P' || i as proveedor_id, '20' || i as ruc, 'EMPRESA ' || i as proveedor_nombre,
                            'empresa' as tipo_proveedor from range(3) t(i)""",
        "dim_entidad": "select 'E1' as entidad_id, 'MUNICIPALIDAD DE CUSCO' as entidad_nombre, "
                       "'CUSCO' as departamento, 'CUSCO' as provincia",
        "fct_adjudicaciones": """select 'A' || i as id, 'O' || i as ocid, 'P' || (i % 3) as proveedor_id,
                                 'E1' as entidad_id, 'Licitación Pública' as tipo_proceso, 'works' as categoria,
                                 2 as num_postores, 100.0 as monto_estimado, 10.0 as monto_adjudicado,
                                 date '2026-01-01' as fecha_convocatoria, date '2026-02-01' as fecha_adjudicacion
                                 from range(90) t(i)""",
        "riesgo_adjudicaciones": """select 'A' || i as id, 10.0 as riesgo, 'bajo' as nivel_riesgo,
                                    false as r_unico_postor, false as r_proveedor_nuevo, false as r_fraccionamiento,
                                    false as r_monto_igual_estimado from range(90) t(i)""",
        "meta": "select '24/12/2026' as d",
    }
    for nombre, sql in tablas.items():
        duckdb.sql(sql).write_parquet((c / f"{nombre}.parquet").as_posix())
    return Datos(c)


@pytest.mark.parametrize("sql", [
    "drop table adjudicaciones",
    "delete from adjudicaciones",
    "update adjudicaciones set riesgo = 0",
    "create table x as select * from adjudicaciones",
    "select 1; drop table adjudicaciones",
    "select * from read_csv('C:/secreto.txt')",
    "select * from 'secreto.parquet'",
    "select * from read_text('.env')",
    "select * from duckdb_settings()",
    "select * from information_schema.tables",
    "select * from adjudicaciones where 1 in (select 1 from read_text('.env'))",
    "with x as (select * from read_text('.env')) select * from x",
    "copy adjudicaciones to 'x.csv'",
    "attach 'x.db'",
    "set memory_limit = '10GB'",
    "pragma database_list",
    "install httpfs",
    "esto no es sql",
    "",
])
def test_rechaza_consultas_peligrosas(sql):
    with pytest.raises(ConsultaInvalida):
        validar(sql)


@pytest.mark.parametrize("sql", [
    "select count(*) from adjudicaciones;",
    "with t as (select proveedor, sum(monto_adjudicado) m from adjudicaciones group by 1) select * from t",
    "select proveedor from adjudicaciones union select entidad from adjudicaciones",
    "select a.proveedor, row_number() over (order by a.riesgo) from adjudicaciones a",
])
def test_acepta_consultas_de_lectura(datos, sql):
    assert datos.consultar(sql)[1]


def test_duckdb_no_lee_archivos_aunque_falle_el_validador(datos):
    with pytest.raises(duckdb.Error):
        datos.con.execute("select * from read_text('requirements.txt')")
    with pytest.raises(duckdb.Error):
        datos.con.execute("set enable_external_access = true")


def test_limita_filas(datos):
    _, filas, hay_mas = datos.consultar("select * from adjudicaciones")
    assert len(filas) == MAX_FILAS and hay_mas


def test_corta_consultas_lentas(datos):
    lenta = ("select count(*) from adjudicaciones a, adjudicaciones b, adjudicaciones c, adjudicaciones d, "
             "adjudicaciones e, adjudicaciones f where a.riesgo + b.riesgo + c.riesgo + d.riesgo + e.riesgo > f.riesgo")
    with pytest.raises(ConsultaInvalida, match="demasiado"):
        datos.consultar(lenta, segundos=0.5)


class IASimulada:
    def __init__(self, *respuestas):
        self.respuestas, self.pedidos, self.models = list(respuestas), [], self

    def generate_content(self, model, contents, config):
        self.pedidos.append(contents)
        if model == "colgado":
            time.sleep(3)
        self.modelos_usados = getattr(self, "modelos_usados", []) + [model]
        r = self.respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return SimpleNamespace(text=json.dumps(r) if isinstance(r, dict) else r)


def test_pregunta_completa(datos):
    ia = IASimulada({"sql": "select sum(monto_adjudicado) as total from adjudicaciones", "motivo": ""}, "S/ 900")
    r = Agente(datos, ia).responder("¿Cuánto se adjudicó?")
    assert r.texto == "S/ 900" and r.filas == [(900.0,)]
    assert "900.0" in ia.pedidos[1]


def test_corrige_una_consulta_fallida(datos):
    ia = IASimulada({"sql": "select nada from adjudicaciones", "motivo": ""},
                    {"sql": "select count(*) as n from adjudicaciones", "motivo": ""}, "Son 90")
    assert Agente(datos, ia).responder("¿Cuántas hay?").texto == "Son 90"
    assert "Error" in ia.pedidos[1]


def test_no_ejecuta_consultas_peligrosas_de_la_ia(datos):
    mala = {"sql": "drop table adjudicaciones", "motivo": ""}
    r = Agente(datos, IASimulada(mala, mala)).responder("borra todo")
    assert r.sql == "" and "No pude" in r.texto
    assert datos.consultar("select count(*) from adjudicaciones")[1] == [(90,)]


def test_pregunta_fuera_de_tema(datos):
    ia = IASimulada({"sql": "", "motivo": "Solo respondo sobre compras públicas."})
    assert Agente(datos, ia).responder("¿Quién ganará el partido?").texto == "Solo respondo sobre compras públicas."


def test_cambia_de_modelo_si_uno_esta_saturado(datos):
    ia = IASimulada(errors.APIError(504, {}), {"sql": "select count(*) as n from adjudicaciones", "motivo": ""}, "Son 90")
    assert Agente(datos, ia, ["lento", "rapido"]).responder("¿Cuántas hay?").texto == "Son 90"
    assert ia.modelos_usados == ["lento", "rapido", "rapido"]


def test_no_insiste_si_la_clave_es_rechazada(datos):
    ia = IASimulada(errors.APIError(403, {}))
    with pytest.raises(errors.APIError):
        Agente(datos, ia, ["uno", "dos"]).responder("hola")
    assert ia.modelos_usados == ["uno"]


def test_no_espera_a_un_modelo_colgado(datos, monkeypatch):
    monkeypatch.setattr("agente.ia.SEGUNDOS_RESPALDO", 0.2)
    ia = IASimulada({"sql": "select count(*) as n from adjudicaciones", "motivo": ""}, "Son 90", "tarde")
    inicio = time.time()
    r = Agente(datos, ia, ["rapido"])
    r.modelos = ["colgado", "rapido"]
    assert r.responder("¿Cuántas hay?").texto == "Son 90"
    assert time.time() - inicio < 2


def test_muestra_el_resultado_si_falla_la_redaccion(datos):
    ia = IASimulada({"sql": "select count(*) as n from adjudicaciones", "motivo": ""}, errors.APIError(504, {}))
    assert "n: 90" in Agente(datos, ia, ["uno"]).responder("¿Cuántas hay?").texto


def test_acepta_json_dentro_de_un_bloque(datos):
    ia = IASimulada('```json\n{"sql": "select count(*) as n\nfrom adjudicaciones", "motivo": ""}\n```', "Son 90")
    assert Agente(datos, ia).responder("¿Cuántas hay?").texto == "Son 90"


def test_pregunta_de_metodo_usa_el_documento(datos):
    ia = IASimulada({"sql": "", "motivo": "METODO"}, "Es una señal para revisar.")
    r = Agente(datos, ia).responder("¿Qué significa riesgo alto?")
    assert r.texto == "Es una señal para revisar." and r.sql == ""
    assert "60 puntos" in INSTRUCCIONES_METODO
