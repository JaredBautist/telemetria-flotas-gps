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

Las dos pruebas de bloqueo concurrente requieren MySQL 8. Para ejecutar también esas pruebas, configura las variables de [.env.example](.env.example) en la terminal con una base dedicada y un usuario de desarrollo autorizado para crear y eliminar la base de pruebas de Django. Usa `DB_ENGINE=mysql` y ejecuta `.venv/bin/python backend/manage.py test telemetry`.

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
