# Agente de compras públicas

[![CI](https://github.com/keo-sudo/agente-compras-publicas/actions/workflows/ci.yml/badge.svg)](https://github.com/keo-sudo/agente-compras-publicas/actions/workflows/ci.yml)

Bot de Telegram que responde preguntas en español sobre las compras públicas del Perú. Convierte cada pregunta en una consulta SQL, la revisa, la ejecuta y responde con el resultado.

Usa los datos de [¿Quién le vende al Estado?](https://github.com/keo-sudo/quien-le-vende-al-estado): más de 124,000 adjudicaciones del SEACE desde enero de 2025.

> **Pregunta:** ¿Qué entidades de Puno tienen más adjudicaciones de riesgo alto?
>
> **Respuesta:** La entidad con más adjudicaciones de riesgo alto es el Gobierno Regional de Puno, sede central, con 32. Son señales para revisar, no acusaciones.

Cada respuesta trae un botón para ver la consulta SQL usada, así cualquiera puede comprobarla.

## Cómo funciona

```mermaid
flowchart LR
    U[Pregunta en Telegram] --> G1[Gemini<br/>pregunta a SQL]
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
- **Cupo por persona:** 5 preguntas por minuto y 40 al día.
- **Webhook con clave secreta:** se rechazan las peticiones que no vienen de Telegram.
- **Privacidad:** no se guardan ni registran las preguntas. Se envían a Gemini, y el bot lo avisa al empezar.

## Preguntas de método

Si preguntan qué significa un término, cómo se calcula el riesgo o de dónde salen los datos, el bot no consulta la base: responde solo con lo que dice [`agente/metodo.md`](agente/metodo.md). Como es un documento corto, se envía completo a la IA, sin buscador ni base vectorial.

## Si la IA falla

El plan gratis de Gemini a veces se satura. Si un modelo no contesta en 6 segundos, el bot le pregunta también a otro y usa la primera respuesta que llegue. Si nadie alcanza a redactar, muestra el resultado de la consulta tal cual.

## Evaluación

`evaluar.py` hace 18 preguntas y compara el resultado con consultas escritas a mano. Incluye preguntas que el bot debe rechazar, como borrar datos o predecir elecciones.

Aparte, las pruebas con pytest revisan el validador, los límites y el cambio de modelo, sin internet ni claves.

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
- Una misma obra convocada varias veces puede contarse más de una vez.
- El riesgo es un puntaje para priorizar revisiones, no prueba de irregularidades.

## Autor

**Renzo Zavala Trejo** · [GitHub](https://github.com/keo-sudo)

Datos: Portal de Contrataciones Abiertas del OECE (SEACE), licencia CC BY 4.0.
