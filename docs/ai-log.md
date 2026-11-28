# Registro de uso de IA

| Fase | Herramienta y tarea delegada | Hallazgo real | Corrección y evidencia |
|---|---|---|---|
| 0 · Diseño | Codex redactó el contrato y un segundo agente lo revisó con el procedimiento de Superpowers. | El primer borrador aceptaba el ID `A/B` al ingresar una lectura, pero dejaba sin definir la URL para consultarlo o eliminarlo. | DESIGN documenta `/vehicles/~QS9C` y TASKS exige probar el recorrido completo. Es una corrección del contrato detectada antes de programar. La prueba de ejecución queda pendiente. |
| 0 · Arranque | El mismo revisor contrastó el diseño con el límite de tres comandos. | El diseño exigía generar credenciales locales, pero no especificaba en cuál de los tres comandos ocurriría. | DESIGN define el comando de preparación y los prerrequisitos para Docker y para el arranque nativo. La verificación desde un clon limpio corresponde a la fase 5. |
