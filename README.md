# Agente de compras públicas

[![CI](https://github.com/keo-sudo/agente-compras-publicas/actions/workflows/ci.yml/badge.svg)](https://github.com/keo-sudo/agente-compras-publicas/actions/workflows/ci.yml)
[![Telegram](https://img.shields.io/badge/Telegram-probar%20el%20bot-26A5E4)](https://t.me/compras_publicas_peru_bot)

Agente de IA que responde preguntas en español sobre las compras públicas del Perú, por Telegram o en el [chat de la página web](https://keo-sudo.github.io/quien-le-vende-al-estado/). Convierte cada pregunta en una consulta SQL, la revisa, la ejecuta y responde con el resultado.

Usa los datos de [¿Quién le vende al Estado?](https://github.com/keo-sudo/quien-le-vende-al-estado): más de 120,000 adjudicaciones del SEACE desde enero de 2025.

**[Probarlo en la página web](https://keo-sudo.github.io/quien-le-vende-al-estado/)** (robot de la esquina) · **[Probarlo en Telegram](https://t.me/compras_publicas_peru_bot)**

<img src="docs/img/qr.png" alt="Código QR del bot en Telegram" width="160">

Está en un servidor gratuito que se duerme si nadie lo usa: la primera respuesta puede tardar alrededor de un minuto.

## Ejemplo

> **¿Qué empresa ganó más obras en Cusco en 2026?**
>
> La empresa que ganó más obras en Cusco en 2026, según la cantidad de adjudicaciones, fue DHL YENIFER E.I.R.L., con un empate en cantidad junto a otros proveedores.
>
> 1. DHL YENIFER E.I.R.L.: 2 obras adjudicadas por S/ 5.8 millones
> 2. GRUPO MENASGO E.I.R.L.: 2 obras adjudicadas por S/ 4.9 millones
> 3. ...

El botón "Ver consulta" muestra el SQL usado, así cualquiera puede comprobar la respuesta:

```sql
SELECT proveedor_id, proveedor, tipo_proveedor, COUNT(*) AS cantidad, SUM(monto_adjudicado) AS monto
FROM adjudicaciones
WHERE categoria = 'obras' AND departamento = 'CUSCO' AND year(fecha_adjudicacion) = 2026
GROUP BY proveedor_id, proveedor, tipo_proveedor
ORDER BY cantidad DESC, monto DESC LIMIT 10
```

## Cómo funciona

```mermaid
flowchart LR
    U[Pregunta en Telegram<br/>o en la página web] --> G1[Gemini<br/>pregunta a SQL]
    G1 --> V{Validador<br/>solo lectura}
    V -- rechazada: un reintento --> G1
    V -- aprobada --> D[(DuckDB<br/>datos en Parquet)]
    D --> G2[Gemini<br/>redacta la respuesta]
    G2 --> R[Respuesta + SQL]
```

## Seguridad

La consulta la escribe una IA, así que se trata como texto no confiable:

- **Validador:** analiza el SQL y solo acepta un `SELECT` sobre la tabla `adjudicaciones`.
- **Base aislada:** DuckDB queda sin acceso a archivos ni internet, y ese ajuste no se puede revertir.
- **Límites:** 10 segundos por consulta, 50 filas, 512 MB de memoria.
- **Cupo por persona:** 5 preguntas por minuto y 40 al día. El chat web tiene además un tope de 150 al día entre todos.
- **Chat web:** solo acepta peticiones que vienen de la página del proyecto. La clave de Gemini nunca llega al navegador.
- **Webhook con clave secreta:** se rechazan las peticiones que no vienen de Telegram.
- **Privacidad:** no se guardan ni registran las preguntas. Se envían a Gemini, y se avisa al empezar.

## Preguntas de método

Si preguntan qué significa un término, cómo se calcula el riesgo o de dónde salen los datos, el bot no consulta la base: responde solo con lo que dice [`agente/metodo.md`](agente/metodo.md). Como es un documento corto, se envía completo a la IA, sin buscador ni base vectorial.

## Si la IA falla

El plan gratis de Gemini a veces se satura. Si un modelo no contesta en 6 segundos, el bot le pregunta también a otro y usa la primera respuesta que llegue. Si nadie alcanza a redactar, muestra el resultado de la consulta tal cual.

## Evaluación

`evaluar.py` hace 18 preguntas y compara el resultado con consultas escritas a mano. Incluye preguntas que el bot debe rechazar, como borrar datos o predecir elecciones.

**Último resultado: 18 de 18** con gemini-3.5-flash-lite (24/12/2026). La primera medición, con 13 preguntas, dio 12 de 13. Es una muestra pequeña: sirve para detectar si un cambio empeora el bot, no garantiza que siempre acierte.

Aparte, las pruebas con pytest revisan el validador, los límites y el cambio de modelo, sin internet ni claves.

## Publicación

El bot corre en Render con el `Dockerfile` del repositorio. Ahí Telegram le envía los mensajes por webhook y la página web usa `/chat` (`agente/web.py`); en una laptop funciona por consulta periódica, sin configurar nada. No uses el mismo bot en los dos lados a la vez: al encenderlo en la laptop se desconecta el de Render.

## Cómo ejecutarlo

Necesitas Python 3.11 o superior, un bot creado con [@BotFather](https://t.me/BotFather) y una clave de [Google AI Studio](https://aistudio.google.com/apikey). Comandos para PowerShell:

```powershell
git clone https://github.com/keo-sudo/agente-compras-publicas.git
cd agente-compras-publicas
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Pega tus claves en `.env` y elige qué ejecutar:

```powershell
python preguntar.py      # preguntas desde la terminal
python bot.py            # bot de Telegram
python evaluar.py        # mide los aciertos de la IA
python -m pytest -q      # pruebas
```

## Limitaciones

- La IA puede interpretar mal una pregunta ambigua. Por eso se muestra la consulta.
- Los montos son adjudicados, no pagados, y los de otras monedas se convierten a soles con un solo tipo de cambio.
- Las compras convocadas otra vez se cuentan una sola vez, pero alguna puede escaparse si cambió la descripción.
- El riesgo es un puntaje para priorizar revisiones, no prueba de irregularidades.

## Autor

**Renzo Zavala Trejo** · [GitHub](https://github.com/keo-sudo)

Datos: Portal de Contrataciones Abiertas del OECE (SEACE), licencia CC BY 4.0.
