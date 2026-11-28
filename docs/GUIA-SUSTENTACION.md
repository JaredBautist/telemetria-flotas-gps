# Guía de sustentación

Guion para un video de 5 a 6 minutos (el PDF permite de 3 a 7). Graba la pantalla con tu cara visible y súbelo a YouTube como «No listado». Después reemplaza `TODO: enlace YouTube no listado` en el README.

## Antes de grabar

1. `docker compose up --build -d` y espera a que <http://localhost:3000> muestre «Aún no hay vehículos reportando».
2. Abre una terminal grande al lado del navegador.
3. Abre en el editor `backend/telemetry/status.py`, `backend/telemetry/repository.py` y `frontend/hooks/useVehicles.ts`.
4. Si ya habías hecho una corrida, usa `docker compose down -v` y vuelve a levantar el stack para partir con la base vacía.

## Guion

| Tiempo | Qué mostrar | Qué decir |
|---|---|---|
| 0:00 – 0:30 | Tu cara y el README | Quién eres. El sistema recibe coordenadas, decide el estado de cada vehículo y lo muestra en un mapa. Tres programas: API, panel y simulador. |
| 0:30 – 1:30 | `docker compose --profile simulator up simulator` | Cinco vehículos, uno cada 3 a 5 s. Señala una línea con un error inyectado y su 400 con el mensaje. VH-003 no se mueve y VH-004 se calla 150 s. |
| 1:30 – 2:45 | El panel | El encabezado dice «En vivo (SSE)»: los cambios llegan apenas se guardan. «Última actualización» cuenta los segundos. Los marcadores se mueven. «Ver en mapa» abre el popup y un clic en el marcador selecciona la fila. Al minuto VH-003 pasa a Detenido. |
| 2:45 – 3:15 | Terminal: `docker compose stop api`, luego `start api` | El stream se corta y el panel pasa a «Consulta cada 5 s». Conserva los datos y muestra el aviso, y el simulador espera cada vez más entre reintentos. Al volver el API, todo se recupera solo. |
| 3:15 – 3:45 | Eliminar un vehículo | La confirmación nombra el vehículo. Tras confirmar, desaparece de la lista y del mapa. Si el simulador vuelve a enviar ese ID, reaparece con historial nuevo. |
| 3:45 – 5:00 | `status.py` y `repository.py` | Por qué el estado se calcula al consultar: un vehículo sin señal no avisa. Los dos relojes del servidor. Por qué la hora del servidor y no la del GPS. El bloqueo por vehículo para escrituras simultáneas y el borrado. |
| 5:00 – 5:30 | `stream.py` y `useVehicles.ts` | El servidor envía la flota al conectarse, tras cada cambio confirmado y cada 3 s. Si el stream falla, el panel usa un solo ciclo de polling que espera 5 s desde que termina cada consulta. Un borrado invalida las respuestas viejas que estaban en camino. |
| 5:30 – 6:00 | README: reflexión y reporte de IA | Cuenta un error real de la IA que encontraste, por ejemplo el mapa que pasaba las pruebas pero no cargaba en el navegador. Cierra diciendo qué harías con más tiempo: retención del historial y autenticación. |

Para ver «Sin señal» sin esperar, deja correr el simulador unos 2 minutos y medio antes de mostrar el panel. Con VH-004 en rojo se ven los tres estados a la vez.

## Preguntas probables

**¿Por qué MySQL y no un diccionario en memoria?**
El diccionario se pierde al reiniciar y no muestra cómo manejar escrituras simultáneas. Con MySQL hay historial, restricciones de rango en la base y bloqueo por fila.

**¿Por qué dos tablas?**
`GpsReading` guarda todo el historial y `Vehicle` solo la última posición. El listado lee una fila por vehículo y no tiene que recorrer el historial en cada consulta.

**¿Por qué no guardar el estado en la base?**
Porque «Sin señal» ocurre cuando no llega nada. Haría falta un proceso que revisara la tabla cada segundo. Calcularlo al consultar con dos relojes siempre da el resultado correcto.

**¿Qué pasa si el reloj del GPS está mal?**
No afecta al estado, porque se usa la hora en que el servidor recibió la lectura. La hora del dispositivo se guarda aparte en el historial.

**¿Qué pasa si llegan dos lecturas del mismo vehículo al mismo tiempo?**
La segunda espera el bloqueo de fila de la primera, así que se guardan las dos y la última posición es la de la última transacción. Si las dos intentan crear el vehículo, una gana y la otra toma su bloqueo y actualiza.

**¿Por qué comparar con 6 decimales?**
6 decimales son unos 11 cm. Sirve para no tomar como movimiento diferencias de redondeo entre el envío y el almacenamiento. Las coordenadas completas se guardan igual.

**¿Por qué SSE y no WebSockets?**
El panel solo recibe datos. SSE es HTTP normal, el navegador lo trae incorporado (`EventSource`) y no exige otro protocolo. WebSockets sirve cuando el cliente también tiene que enviar mensajes por el mismo canal.

**¿Por qué el stream envía datos cada 3 s si no hay cambios?**
Porque «Sin señal» ocurre justamente cuando nadie envía nada. Sin ese envío periódico, el panel no se enteraría. Además mantiene viva la conexión.

**¿Qué pasa con varios servidores?**
El aviso de cambios es un contador en memoria de un solo proceso. Con varios procesos haría falta un canal compartido como Redis pub/sub. Igual, el envío cada 3 s acota el retraso.

**¿Por qué el panel no reintenta SSE?**
Para que haya un solo mecanismo activo y sea fácil de razonar. Si el stream falla, el panel queda en polling cada 5 s, que es lo que pide el PDF.

**¿Por qué un ID como `A/B` se consulta con `~QS9C`?**
La barra rompería la ruta. Los IDs simples se usan tal cual y los demás se codifican en base64url con un `~` delante. El panel aplica la misma regla y una prueba verifica que coincidan.

**¿Qué pasa si el mapa no carga?**
El panel avisa que falló el mapa y la lista sigue funcionando. Es un error distinto al de conexión con el API.

**¿Cómo verificaste lo que generó la IA?**
Cada fase tiene pruebas, y además ejecuté el sistema completo: el simulador contra MySQL durante más de dos minutos, caídas del API y el panel en un navegador real. Así apareció el error del mapa, que las pruebas unitarias no detectaban.

**¿Qué mejorarías?**
Una política de retención del historial, autenticación y límite de peticiones si se publicara, y un canal compartido para SSE si el API corriera en varios procesos.
