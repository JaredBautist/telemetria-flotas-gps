# Telemetría de flotas GPS

Prueba técnica para recibir coordenadas de vehículos y mostrar su última posición y estado en un panel de monitoreo. El backend utiliza Python 3.12, Django REST Framework y MySQL 8.

## Especificación

| Documento | Contenido |
|---|---|
| [Requisitos](.kiro/specs/fleet-telemetry/requirements.md) | Historias de usuario y criterios de aceptación numerados |
| [Diseño](.kiro/specs/fleet-telemetry/design.md) | Contratos HTTP, modelo de datos, concurrencia y decisiones técnicas |
| [Plan de implementación](.kiro/specs/fleet-telemetry/tasks.md) | Tareas por fase, criterios asociados y evidencia para cerrarlas |
| [Registro de IA](docs/ai-log.md) | Hallazgos y correcciones que servirán para la sustentación |

La carpeta `.kiro/specs/fleet-telemetry/` sigue el flujo de requisitos, diseño y tareas de [Kiro Feature Specs](https://kiro.dev/docs/specs/feature-specs/).

## Probar la ingesta

Desde la raíz, prepara un entorno Python 3.12 con las dependencias de compilación de `mysqlclient` (compilador C, cabeceras de MySQL o MariaDB y `pkg-config`).

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
SECRET_KEY="$(openssl rand -hex 32)" DB_ENGINE=sqlite .venv/bin/python backend/manage.py test telemetry
```

Las pruebas de bloqueo concurrente requieren MySQL 8. Para ejecutarlas, configura las variables de [.env.example](.env.example) en la terminal con una base dedicada y un usuario de desarrollo autorizado para crear y eliminar la base de pruebas de Django. Usa `DB_ENGINE=mysql` y ejecuta `.venv/bin/python backend/manage.py test telemetry`.

Con MySQL configurado, aplica la migración e inicia la API local. El puerto 8001 de este ejemplo permite probarla aunque otra aplicación esté usando el 8000.

```bash
.venv/bin/python backend/manage.py migrate
.venv/bin/python backend/manage.py runserver 127.0.0.1:8001
```

En otra terminal puedes comprobar la conexión a la base y enviar una lectura.

```bash
curl -i http://127.0.0.1:8001/health
curl -i http://127.0.0.1:8001/gps -H 'Content-Type: application/json' \
  -d '{"vehicle_id":"VH-001","lat":4.711,"lng":-74.0721,"timestamp":"2026-11-27T09:30:00-05:00"}'
```

La API devuelve `201` con la hora del dispositivo normalizada a `14:30:00Z` y la hora de recepción en `received_at`. Cambiar la latitud a `91` devuelve `400` y conserva intacta la lectura anterior.

## Consultar y eliminar un vehículo

Después de enviar la lectura anterior, estos comandos permiten seguir el recorrido completo.

```bash
curl -i http://127.0.0.1:8001/vehicles
curl -i http://127.0.0.1:8001/vehicles/VH-001
curl -i -X DELETE http://127.0.0.1:8001/vehicles/VH-001
curl -i http://127.0.0.1:8001/vehicles/VH-001
```

El listado se ordena por ID y devuelve `[]` cuando la flota está vacía. Cada vehículo muestra `vehicle_id`, `last_lat`, `last_lng`, `last_seen` y `status`. El detalle usa los mismos cinco campos. El borrado elimina también el historial de ese vehículo y devuelve `204` con cuerpo vacío. La última consulta devuelve `404` con `{"error":"Vehículo no encontrado"}`. Si llega otra lectura válida para el mismo ID, se crea un vehículo con historial nuevo.

Los identificadores distinguen mayúsculas y minúsculas. Para un ID que contiene una barra, como `A/B`, la ruta de consulta y eliminación es `/vehicles/~QS9C`. El JSON sigue mostrando `A/B`. El [contrato de rutas](.kiro/specs/fleet-telemetry/design.md#http-contract) detalla la codificación de caracteres especiales.

El estado se calcula en cada consulta con la hora del servidor. La tabla usa los umbrales predeterminados.

| Qué ocurrió al consultar | Estado |
|---|---|
| Han pasado más de 120 s desde la recepción más reciente | Sin señal |
| Hay señal y el último cambio de posición ocurrió hace 60 s o menos | En movimiento |
| Hay señal y el último cambio de posición ocurrió hace más de 60 s | Detenido |

La primera lectura inicia ambos relojes. Reenviar la misma posición renueva la señal. El reloj de movimiento avanza únicamente cuando alguna coordenada cambia al redondearla a seis decimales. La base conserva las coordenadas completas. Por ejemplo, si un vehículo guarda silencio tras su primera lectura, a los 120 s figura como detenido y a los 121 s figura sin señal.

Puedes configurar los umbrales mediante `MOVING_WINDOW_SECONDS` y `NO_SIGNAL_SECONDS` antes de iniciar la API.
