# Telemetría de flotas GPS

Prototipo que recibe coordenadas de vehículos, calcula si cada uno está en movimiento, detenido o sin señal, y los muestra en un panel web con mapa. Incluye un simulador que envía datos de cinco vehículos con un 10 % de errores intencionales.

**Video de sustentación:** TODO: enlace YouTube no listado

![Panel de monitoreo con la lista de vehículos y el mapa de Bogotá](docs/captura-panel.png)

| Parte | Tecnología | Carpeta |
|---|---|---|
| API REST | Python 3.12, Django 5.2, Django REST Framework, uvicorn | `backend/` |
| Base de datos | MySQL 8 | `docker-compose.yml` |
| Panel | Next.js 16, React 19, TypeScript, Tailwind CSS, Leaflet con mosaicos de OpenFreeMap | `frontend/` |
| Simulador | Python 3.12 con `requests` | `simulator/` |

## Cómo correrlo

### Con Docker (recomendado)

Requisitos: Docker con Compose, un shell POSIX y OpenSSL.

```bash
./scripts/setup-local                                # 1. crea .env con contraseñas aleatorias
docker compose up --build -d                         # 2. levanta MySQL, el API y el panel
docker compose --profile simulator up simulator      # 3. inicia el simulador (Ctrl+C lo detiene)
```

El paso 1 es obligatorio: sin `.env`, Compose se detiene con el mensaje «falta .env; ejecuta primero ./scripts/setup-local».

Abre <http://localhost:3000>. El API queda en <http://localhost:8000>. Si alguno de esos puertos está ocupado, cambia `WEB_PORT` o `API_PORT` en `.env` antes del paso 2.

Para correr todas las pruebas con el stack levantado: `./scripts/test`. Ejecuta 46 pruebas del backend contra MySQL 8, 5 del simulador y 5 del panel.

### Sin Docker

Requisitos: Python 3.12, Node 22, MySQL 8 en marcha y lo necesario para compilar `mysqlclient` (compilador C, cabeceras de MySQL o MariaDB y `pkg-config`).

```bash
./scripts/setup-local --native    # 1. .env, dependencias, base de datos y migración
./scripts/run-local               # 2. API y panel
./scripts/run-simulator           # 3. en otra terminal
```

El paso 1 crea la base y el usuario con `mysql -uroot`. Si tu instalación usa otra forma de entrar como administrador, indícala con `MYSQL_ADMIN="sudo mysql" ./scripts/setup-local --native`.

## Arquitectura

```mermaid
flowchart LR
    S[Simulador Python] -->|POST /gps cada 3-5 s| A[API Django REST]
    A -->|transacción con bloqueo por vehículo| DB[(MySQL 8)]
    W[Panel Next.js] -->|SSE /vehicles/stream<br/>respaldo: GET /vehicles cada 5 s<br/>DELETE /vehicles/id| A
    W -->|mosaicos vectoriales| M[OpenFreeMap]
```

Son tres programas independientes que solo comparten el contrato HTTP. Separarlos permite probar y explicar cada uno por su cuenta, y el simulador funciona como cualquier dispositivo externo.

Dentro del backend, cada archivo tiene una sola responsabilidad:

| Archivo | Qué hace |
|---|---|
| `serializers.py` | Valida el JSON de entrada con los tipos originales. Rechaza, por ejemplo, `"4.7"` como texto, `true` o `NaN`. |
| `repository.py` | Guarda la lectura y actualiza la última posición en una sola transacción. |
| `status.py` | Regla pura que decide el estado a partir de dos relojes y la hora actual. No depende de Django. |
| `snapshots.py` | Lee la flota en una consulta y calcula el estado de todos con la misma hora. |
| `views.py` | Traduce HTTP: códigos de estado y cuerpos de respuesta. |
| `stream.py` | Flujo SSE con la misma lista que `GET /vehicles`. |
| `errors.py` | Convierte cualquier error en JSON en español, sin trazas internas. |

### Decisiones principales

**MySQL en lugar de memoria.** Un diccionario en memoria pierde todo al reiniciar y no muestra cómo se manejan escrituras simultáneas. Guardo dos tablas: `GpsReading` es el historial completo y `Vehicle` guarda la última posición de cada vehículo. Así `GET /vehicles` lee una fila por vehículo en lugar de recorrer todo el historial en cada consulta. El costo es una escritura extra por lectura.

**El estado se calcula al consultar, no se guarda.** Un vehículo que deja de transmitir no envía nada que avise que perdió la señal. Si el estado estuviera guardado, haría falta un proceso que lo revisara cada cierto tiempo. En cambio guardo dos relojes del servidor:

- `last_seen`: cuándo llegó la última lectura.
- `last_moved_at`: cuándo cambió la posición por última vez, comparando con 6 decimales (unos 11 cm).

| Al consultar | Estado |
|---|---|
| Han pasado más de 120 s desde la última lectura | Sin señal |
| La posición cambió hace 60 s o menos | En movimiento |
| La posición no cambia desde hace más de 60 s | Detenido |

Uso la hora del servidor, no la del dispositivo, porque el reloj de un GPS puede estar desfasado. La hora reportada por el dispositivo se guarda aparte en el historial. Los umbrales se configuran con `MOVING_WINDOW_SECONDS` y `NO_SIGNAL_SECONDS`.

**Escrituras simultáneas.** Si llegan dos lecturas del mismo vehículo al mismo tiempo, la segunda espera el bloqueo de fila (`SELECT ... FOR UPDATE`) de la primera. Si dos lecturas intentan crear el mismo vehículo nuevo, una gana y la otra actualiza la fila ganadora. Un borrado toma el mismo bloqueo, así que una lectura queda antes del borrado (y se borra con él) o después (y crea un vehículo nuevo).

**SSE con polling de respaldo (bonus).** El panel abre `GET /vehicles/stream`, un flujo de Server-Sent Events que envía la flota completa al conectarse, justo después de cada lectura o borrado confirmado, y al menos cada 3 s. Ese envío periódico deja ver el paso a «Sin señal» aunque nadie transmita, y mantiene la conexión activa. Elegí SSE y no WebSockets porque el panel solo recibe datos: SSE usa HTTP normal, el navegador lo trae incorporado (`EventSource`) y no exige otro protocolo. Si el stream falla, el panel lo cierra y pasa a un único ciclo de consultas a `GET /vehicles`, 5 s después de que termina cada una, como pide el PDF. Si el API no responde, conserva los últimos datos, muestra un aviso y sigue reintentando. El encabezado indica qué modo está activo: «En vivo (SSE)» o «Consulta cada 5 s».

El aviso de cambios es un contador en memoria del proceso del API. Alcanza para esta demo, que corre un solo proceso. Con varios procesos o servidores haría falta un canal compartido, por ejemplo Redis pub/sub.

**Mapa en tiempo real, no datos fijos.** El PDF permitía usar datos estáticos en el mapa. Lo conecté a los datos reales porque es justamente lo que se quiere ver: el marcador de cada vehículo se mueve con el simulador. Leaflet maneja el mapa y los marcadores, y los mosaicos vienen de OpenFreeMap, que no pide clave de API.

**IDs con caracteres especiales.** Si un dispositivo envía `A/B`, la barra rompería la ruta `/vehicles/A/B`. Los IDs simples como `VH-001` se usan tal cual. Los demás se codifican como `~` seguido del ID en base64url, así que `A/B` se consulta en `/vehicles/~QS9C`. El panel hace esa codificación por su cuenta.

## API

| Método y ruta | Respuesta correcta | Errores |
|---|---|---|
| `POST /gps` | 201 con la lectura guardada | 400 con el campo inválido |
| `GET /vehicles` | 200 con la lista ordenada por ID (o `[]`) | — |
| `GET /vehicles/stream` | 200 `text/event-stream`: evento `snapshot` con la misma lista | 405 con otros métodos |
| `GET /vehicles/<id>` | 200 con el vehículo | 404 `{"error":"Vehículo no encontrado"}` |
| `DELETE /vehicles/<id>` | 204 sin cuerpo, borra también el historial | 404 |
| `GET /health` | 200 si el API llega a la base | 503 si no |

Ejemplos con el stack levantado:

```bash
curl -i http://localhost:8000/gps -H 'Content-Type: application/json' \
  -d '{"vehicle_id":"VH-001","lat":4.7110,"lng":-74.0721,"timestamp":"2025-06-01T10:00:00Z"}'
# 201 {"vehicle_id":"VH-001","lat":4.711,"lng":-74.0721,"timestamp":"2025-06-01T10:00:00Z","received_at":"..."}

curl -i http://localhost:8000/gps -H 'Content-Type: application/json' \
  -d '{"vehicle_id":"VH-001","lat":91,"lng":-74.0721,"timestamp":"2025-06-01T10:00:00Z"}'
# 400 {"error":"Datos inválidos","message":"El campo 'lat' debe estar entre -90 y 90","fields":{"lat":"..."}}

curl -i http://localhost:8000/vehicles
curl -i http://localhost:8000/vehicles/VH-001
curl -i -X DELETE http://localhost:8000/vehicles/VH-001   # 204
curl -i http://localhost:8000/vehicles/VH-001             # 404
```

Reglas de validación: `vehicle_id` es texto de 1 a 64 caracteres sin contar espacios al inicio y al final. `lat` es un número entre -90 y 90 y `lng` entre -180 y 180, con los extremos incluidos. `timestamp` es una fecha y hora ISO 8601; sin zona horaria se asume UTC. Si varios campos fallan, `fields` los lista todos. Una petición inválida no modifica la base.

## Simulador

```bash
docker compose --profile simulator up simulator
# o, sin Docker: ./scripts/run-simulator --vehicles 5 --error-rate 0.1 --seed 42
```

| Vehículo | Comportamiento |
|---|---|
| VH-001, VH-002, VH-005 | Se mueven por Bogotá con pasos pequeños y un rumbo que cambia poco a poco |
| VH-003 | Repite siempre la misma posición, así que pasa a «Detenido» al minuto |
| VH-004 | Después de cada lectura correcta se queda callado 150 s, así que pasa a «Sin señal» |

Cada vehículo envía una lectura cada 3 a 5 segundos. Alrededor del 10 % de los envíos llevan un error a propósito: falta un campo, latitud o longitud fuera de rango, hora inválida, ID vacío o latitud como texto. Cada línea del log muestra el vehículo, el error inyectado, el código HTTP y el mensaje del API. Si el API se cae, el simulador espera 3, 6, 12… hasta 30 s entre reintentos. Al detenerlo con Ctrl+C imprime un resumen como este:

```text
Enviados: 167 | OK: 143 | Errores esperados: 24 | Fallos inesperados: 0
```

«Fallos inesperados» cuenta cualquier respuesta que no corresponda: un dato válido rechazado, uno inválido aceptado o un error de red.

## Pruebas

| Suite | Qué cubre | Cómo correrla |
|---|---|---|
| Backend (46) | Validación de cada campo, límites de 60 y 120 s, borrado y recreación, IDs especiales, escrituras simultáneas en MySQL y eventos SSE | `./scripts/test` o `DB_ENGINE=sqlite` en local |
| Simulador (5) | Que el recorrido no salga de Bogotá, la inyección de errores con probabilidad 0 y 1, la espera entre reintentos y el cierre | `python -m unittest` en `simulator/` |
| Panel (5) | Codificación de IDs igual a la del API, textos de «hace N segundos», hora local y conteos por estado | `npm test` en `frontend/` |

Además revisé el panel en Chromium con Playwright: en 390, 768 y 1440 px, tema claro y oscuro, con una caída y recuperación del API y el borrado con confirmación. Con SSE, un vehículo nuevo apareció en 0,3 s sin ninguna consulta a `GET /vehicles`. Al detener el API, el panel pasó a polling, y tras la recuperación hizo 2 consultas en 11 s: un solo ciclo.

## Pregunta de reflexión: caché y base de datos al eliminar un vehículo

Al eliminar un vehículo hay que garantizar que también se elimine o invalide su información en Redis, para que el sistema no muestre datos obsoletos. La base de datos es la fuente principal de información, así que el orden importa: primero se elimina en la base de datos y, solo cuando ese borrado está confirmado, se borra la clave en Redis. Si se hiciera al revés y fallara la base, Redis quedaría sin un vehículo que sigue existiendo.

También hay que contemplar los errores. Si Redis no responde en ese momento, la invalidación se guarda como pendiente y se reintenta hasta que se cumpla. Otro caso es una consulta que leyó el vehículo justo antes del borrado y lo vuelve a guardar en el caché justo después; se puede evitar con un número de versión o una marca temporal de "eliminado". Por último, todas las claves deberían tener un tiempo de expiración (TTL), para que, si algo falla, el dato obsoleto no dure más que ese tiempo.

## Reporte de IA

**1. ¿Qué herramientas de IA usé?**

- **Codex (OpenAI):** para el backend y la primera versión de la especificación.
- **Claude Code (Anthropic):** para el simulador, el panel, el empaquetado con Docker, la documentación y las pruebas en un navegador real con Playwright.
- **Formato de Kiro Feature Specs:** para organizar requisitos, diseño y tareas en `.kiro/specs/fleet-telemetry/`.

**Metodología: Spec-Driven Development.** Trabajé con desarrollo guiado por especificaciones: antes de escribir código definí qué debía hacer el sistema y cómo se iba a comprobar. El flujo fue siempre el mismo:

1. **Requisitos** (`requirements.md`): historias de usuario con 42 criterios de aceptación numerados.
2. **Diseño** (`design.md`): contratos HTTP, modelo de datos y decisiones técnicas.
3. **Tareas** (`tasks.md`): el plan por fases. Cada tarea indica qué criterios cumple y la evidencia que la cierra.

La IA trabajó dentro de ese marco: implementaba una tarea, se verificaba contra sus criterios y solo entonces se marcaba como hecha. Así cada línea de código tiene un requisito que la justifica, y la especificación sirvió como punto de control para auditar lo que generaba la IA.

**2. ¿Para qué tareas me apoyé en la IA?**

- **Requisitos y orden del trabajo:** los definí yo. Decidí qué debía hacer el sistema y en qué orden se construía cada fase (backend, simulador, panel, Docker, documentación y SSE). La IA me ayudó a redactarlos en formato de criterios de aceptación.
- **Código:** lo escribió la IA, pero cada fase pasó por mi auditoría antes del commit. Revisaba que cumpliera los requisitos, que los nombres y las responsabilidades fueran claros y que yo pudiera explicar cada parte.
- **Pruebas:** las automaticé con la IA: pruebas del backend contra MySQL, del simulador y del panel, además de la revisión en el navegador.
- **Decisiones de diseño:** calcular el estado al consultar, usar la hora del servidor, SSE con polling de respaldo y el mapa con datos en vivo.

**3. ¿Qué errores de la IA encontré y cómo los corregí?**

- **El contenedor de la base de datos no iniciaba.** Al levantar el proyecto con `docker compose up`, MySQL se reiniciaba una y otra vez y el API y el panel nunca arrancaban. La causa era que faltaba el archivo `.env` con las credenciales: la IA había configurado Compose de forma que, sin ese archivo, dejaba las contraseñas vacías sin avisar, y MySQL se niega a inicializar sin contraseña. Lo corregimos para que Compose se detenga al instante con el mensaje «falta .env; ejecuta primero ./scripts/setup-local», y lo agregué a las instrucciones.
- **Un mapa que pasaba las pruebas pero no cargaba.** Las pruebas unitarias pasaban, pero en el navegador real el mapa base no aparecía (`Worker failed to load`). El empaquetado de Next.js movía un archivo que MapLibre busca por ruta relativa. Ahora ese archivo se sirve desde `public/`.
- **Una hora mal interpretada.** La IA aceptaba `12:30.5Z` como medio segundo extra, cuando el dispositivo había reportado medio minuto (12:30:30). Lo reproduje por HTTP, se corrigió el parser y quedó una prueba de regresión.

El detalle de cada caso está en el [registro de IA](docs/ai-log.md).

## Especificación y límites conocidos

El proyecto siguió Spec-Driven Development: cada fase partió de estos documentos, y `tasks.md` registra la evidencia con la que se cerró cada tarea.

| Documento | Contenido |
|---|---|
| [Requisitos](.kiro/specs/fleet-telemetry/requirements.md) | Historias de usuario y 42 criterios de aceptación |
| [Diseño](.kiro/specs/fleet-telemetry/design.md) | Contratos HTTP, modelo de datos, concurrencia y decisiones |
| [Tareas](.kiro/specs/fleet-telemetry/tasks.md) | Plan por fases con la evidencia de cada una |
| [Guía de sustentación](docs/GUIA-SUSTENTACION.md) | Guion del video y preguntas probables |

Límites conocidos:

- **Sin autenticación ni límite de peticiones.** Es una demo local que escucha solo en `127.0.0.1`; publicarla requeriría ambas cosas.
- **El historial crece sin límite.** En producción agregaría una política de retención que borre por lotes las lecturas más antiguas, usando el índice `(vehicle, received_at)`.
- **El mapa base necesita internet y WebGL.** Si falla, el panel lo avisa y la lista sigue funcionando.
