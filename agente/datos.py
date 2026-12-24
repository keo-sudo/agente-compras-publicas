"""Descarga los datos publicados y ejecuta consultas de solo lectura sobre ellos."""
import threading
import time
from pathlib import Path

import duckdb
import requests
import sqlglot
from sqlglot import exp

ORIGEN = "https://raw.githubusercontent.com/keo-sudo/quien-le-vende-al-estado/main/publicado"
ARCHIVOS = ["dim_proveedor", "dim_entidad", "fct_adjudicaciones", "riesgo_adjudicaciones", "meta"]
CARPETA = Path(__file__).resolve().parent.parent / "datos"
HORAS_VIGENCIA = 24
MAX_FILAS = 50
MAX_SEGUNDOS = 10
MAX_TEXTO = 200

TABLA = """
create table adjudicaciones as
select f.ocid,
       f.proveedor_id,
       p.proveedor_nombre                          as proveedor,
       p.ruc                                       as ruc_proveedor,
       p.tipo_proveedor,
       e.entidad_nombre                            as entidad,
       e.departamento,
       e.provincia,
       f.tipo_proceso,
       case f.categoria when 'goods' then 'bienes'
                        when 'services' then 'servicios'
                        when 'works' then 'obras' end as categoria,
       f.num_postores,
       f.monto_estimado,
       f.monto_adjudicado,
       f.fecha_convocatoria,
       f.fecha_adjudicacion,
       r.riesgo,
       r.nivel_riesgo,
       r.r_unico_postor                            as regla_unico_postor,
       r.r_proveedor_nuevo                         as regla_proveedor_nuevo,
       r.r_fraccionamiento                         as regla_fraccionamiento,
       r.r_monto_igual_estimado                    as regla_monto_igual_estimado
from read_parquet('{c}/fct_adjudicaciones.parquet') f
join read_parquet('{c}/dim_proveedor.parquet') p using (proveedor_id)
join read_parquet('{c}/dim_entidad.parquet') e using (entidad_id)
join read_parquet('{c}/riesgo_adjudicaciones.parquet') r on r.id = f.id
"""


class ConsultaInvalida(Exception):
    """La consulta no está permitida o no se pudo ejecutar."""


def descargar(carpeta=CARPETA):
    """Baja los Parquet si no existen o si tienen más de un día."""
    carpeta.mkdir(parents=True, exist_ok=True)
    for nombre in ARCHIVOS:
        destino = carpeta / f"{nombre}.parquet"
        existe = destino.exists()
        if existe and time.time() - destino.stat().st_mtime < HORAS_VIGENCIA * 3600:
            continue
        try:
            r = requests.get(f"{ORIGEN}/{nombre}.parquet", timeout=60)
            r.raise_for_status()
        except requests.RequestException:
            if existe:
                continue  # sin internet se usa la copia anterior
            raise
        temporal = destino.with_suffix(".tmp")
        temporal.write_bytes(r.content)
        temporal.replace(destino)


def validar(sql):
    """Acepta una sola consulta SELECT que lea únicamente la tabla adjudicaciones."""
    try:
        partes = [p for p in sqlglot.parse(sql, read="duckdb") if p is not None]
    except sqlglot.errors.SqlglotError as e:
        raise ConsultaInvalida("La consulta no es SQL válido") from e
    if len(partes) != 1:
        raise ConsultaInvalida("Solo se permite una consulta")
    arbol = partes[0]
    if not isinstance(arbol, exp.Query):
        raise ConsultaInvalida("Solo se permiten consultas SELECT")
    if arbol.find(exp.Into, exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Command):
        raise ConsultaInvalida("Solo se permiten consultas de lectura")
    permitidas = {"adjudicaciones"} | {c.alias.lower() for c in arbol.find_all(exp.CTE)}
    for tabla in arbol.find_all(exp.Table):
        if not isinstance(tabla.this, exp.Identifier) or tabla.db or tabla.catalog:
            raise ConsultaInvalida("Solo se puede leer la tabla adjudicaciones")
        if tabla.name.lower() not in permitidas:
            raise ConsultaInvalida(f"La tabla {tabla.name} no existe; usa adjudicaciones")
    return sql.strip().rstrip(";")


class Datos:
    def __init__(self, carpeta=CARPETA):
        ruta = Path(carpeta).as_posix().replace("'", "''")
        self.con = duckdb.connect()
        self.con.execute(TABLA.format(c=ruta))
        self.fecha = self.con.execute(f"select d from read_parquet('{ruta}/meta.parquet')").fetchone()[0]
        # Segunda barrera: DuckDB queda sin acceso a archivos ni internet, y no se puede revertir
        self.con.execute("set memory_limit = '512MB'")
        self.con.execute("set threads = 2")
        self.con.execute("set enable_external_access = false")
        self.con.execute("set lock_configuration = true")

    def consultar(self, sql, segundos=MAX_SEGUNDOS):
        """Devuelve (columnas, filas, hay_mas)."""
        sql = validar(sql)
        cur = self.con.cursor()
        reloj = threading.Timer(segundos, cur.interrupt)
        reloj.start()
        try:
            cur.execute(sql)
            columnas = [c[0] for c in cur.description]
            filas = cur.fetchmany(MAX_FILAS + 1)
        except duckdb.InterruptException as e:
            raise ConsultaInvalida("La consulta tardó demasiado") from e
        except duckdb.Error as e:
            raise ConsultaInvalida(str(e)[:500]) from e
        finally:
            reloj.cancel()
            cur.close()
        recortar = [tuple(v[:MAX_TEXTO] if isinstance(v, str) else v for v in f) for f in filas[:MAX_FILAS]]
        return columnas, recortar, len(filas) > MAX_FILAS
