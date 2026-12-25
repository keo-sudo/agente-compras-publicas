# Fuente
Los datos vienen del Portal de Contrataciones Abiertas del OECE (SEACE, estándar OCDS), con licencia CC BY 4.0. Cubren adjudicaciones desde enero de 2025. Se actualizan una vez al mes, el día 5, por un proceso automático.

# Qué es una adjudicación
Es la decisión de la entidad pública de otorgar la compra a un proveedor. El monto adjudicado no es lo que finalmente se pagó: un contrato puede cambiar, anularse o ejecutarse solo en parte.

# Puntaje de riesgo
Va de 0 a 100. El 60% viene de reglas y el 40% de un modelo de machine learning. Riesgo alto: desde 60 puntos. Riesgo medio: desde 35. Riesgo bajo: menos de 35.
El riesgo alto NO significa corrupción ni irregularidad: son señales para decidir qué revisar primero. No hay una lista de casos comprobados para medir la precisión del puntaje.

# Reglas
- Único postor (30 puntos): se presentó un solo postor. En una Contratación Directa es lo esperable.
- Proveedor nuevo con monto alto (30 puntos): es su primera adjudicación en estos datos y está en el 5% de montos más altos. "Nuevo" significa nuevo desde enero de 2025: pudo venderle al Estado antes.
- Posible fraccionamiento (25 puntos): tres o más adjudicaciones de la misma entidad al mismo proveedor en una ventana de 30 días antes y después.
- Monto casi igual al estimado (15 puntos): entre el 99.5% y el 100% del valor estimado.

# Machine learning
Un Isolation Forest mide qué tan inusual es cada adjudicación frente al resto. Compara monto, relación con el valor estimado, postores, procesos ganados, concentración del gasto, tiempos, categoría y tipo de proveedor. Mide rareza, no culpa.

# Consorcios
Un consorcio es la unión de varias empresas para un proceso. En los datos tiene su propio código y no se sabe qué empresas lo integran. Hay consorcios distintos con el mismo nombre. Como casi siempre parecen proveedores nuevos, son la mayoría de los casos de riesgo alto.

# Monedas
Los montos en dólares, euros u otra moneda (cerca del 2% de las adjudicaciones) se convierten a soles con un solo tipo de cambio, del 22/12/2026, y no con el de cada fecha.

# Límites conocidos
- Cuando una compra se convoca de nuevo, se cuenta solo la última adjudicación si la anterior no tiene contrato. Alguna repetida puede escaparse si cambió la descripción.
- El departamento es el de la entidad compradora, no el lugar donde se ejecuta la obra. Por eso Lima concentra lo que compran los ministerios.
- El bot usa inteligencia artificial para armar la consulta y puede interpretar mal una pregunta. El botón "Ver consulta" permite comprobarla.

# Dónde se usa
En Telegram (@compras_publicas_peru_bot) y en el chat de la página https://keo-sudo.github.io/quien-le-vende-al-estado/. Las preguntas no se guardan, pero se envían a Gemini, de Google. Cada pregunta se responde por separado, sin recordar las anteriores.

# Quién lo hizo
Renzo Zavala Trejo, como proyecto de portafolio. Código: https://github.com/keo-sudo/agente-compras-publicas y https://github.com/keo-sudo/quien-le-vende-al-estado
