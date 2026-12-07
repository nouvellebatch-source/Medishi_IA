# Flujo Medishi de prueba por turnos

`medishi-turnos-audio.json` es un flujo nuevo, desactivado y sin credenciales, inspirado en la rama de audio del archivo suministrado. Recibe un archivo de audio completo por webhook, lo transcribe con el nodo OpenAI, genera una respuesta de orientación y usa ElevenLabs para obtener voz. Devuelve texto y audio en base64 al cliente. El webhook requiere autenticación por cabecera entre servidores. La app deberá llamar a la API de Medishi, que autenticará y autorizará al paciente y enviará la solicitud a n8n.

Es un borrador por turnos. No implementa WebSocket ni recibe audio continuo. La app y la API aún no lo llaman. No se ha verificado su importación o ejecución en la instancia. El prompt es una medida inicial y requiere guardias clínicas, consentimiento y validación adicional. Use datos ficticios.

Al revisar la dirección del editor compartida, la petición HTTPS devolvió HTTP 404 y la herramienta de navegación no pudo abrirla. Esto no determina el estado del flujo privado ni prueba si existe un WebSocket. Para comprobarlo se necesita la dirección `wss://` correspondiente o el nombre del nodo instalado, además de la versión de n8n y un método de prueba autorizado.

## Preparación y comprobaciones

1. Importe el JSON como un flujo nuevo sin reemplazar ni modificar el flujo original. Compruebe que n8n reconozca los nodos y conexiones.
2. Configure Header Auth para el webhook, credenciales OpenAI para transcripción y orientación y la credencial ElevenLabs. Mantenga las claves en el gestor de n8n y restrinja el webhook a la API de Medishi.
3. Seleccione una voz ElevenLabs disponible para su cuenta. La voz de ejemplo proviene del flujo suministrado.
4. Revise el nodo de transcripción. La documentación de n8n indica que puede usar `whisper-1` por defecto y OpenAI anuncia su retirada el 26 de febrero de 2027. Si su versión no permite elegir `gpt-transcribe`, sustituya ese nodo por HTTP Request multipart al endpoint oficial, con la credencial de OpenAI y `model=gpt-transcribe`. Pruebe formato, tamaño y resultado.
5. Configure `audio` como propiedad binaria en el webhook. Envíe un archivo compatible a la URL de test con datos ficticios y verifique texto, audio, errores, autenticación, tamaño, retención y logs. El formato de respuesta depende de las versiones instaladas.
6. La instancia informada es n8n autohospedado 2.1.5 con `n8n-nodes-websocket` 1.0.1. El nuevo archivo `medishi-websocket-turnos.json` usa sus nodos WebSocket Trigger y WebSocket Response para recibir mensajes JSON y responder a la misma conexión. **Cada mensaje debe contener un archivo completo de un turno**, no fragmentos PCM que lleguen simultáneamente. Es un borrador desactivado y sin credenciales. La conexión de ese nodo con OpenAI Realtime para audio continuo aún no está implementada.

## Prueba controlada de WebSocket

El flujo `medishi-websocket-turnos.json` escucha inicialmente en `127.0.0.1:18765/medishi-prueba` dentro del contenedor donde se ejecuta n8n. Importarlo no modifica el flujo original. El token de cabecera es un marcador público `REEMPLAZAR_ANTES_DE_ACTIVAR`. Debe sustituirse de manera segura por un secreto fuerte antes de activar. Si n8n permite usar una variable de entorno en ese campo, configure la referencia y compruebe que resuelve a un valor no vacío. **En la versión 1.0.1 el código del nodo omite la comparación si Expected Token queda vacío**, incluso con Header Token seleccionado. Compruebe que se rechazan conexiones sin token o con token incorrecto antes de exponer el puerto.

Mantenga el listener aislado en la red interna de prueba. Un proxy en otro contenedor no puede acceder a `127.0.0.1` del contenedor n8n. Si se necesita comunicación entre contenedores, configure la red y el binding adecuados, sin publicar directamente el puerto y con TLS y control de acceso en el proxy. El nodo usa un token compartido y no comprueba por sí solo la identidad del paciente. La app debe autenticarse con la API y la API debe vincular la sesión y el consentimiento con el paciente; no incruste el token compartido en Flutter.

El mensaje de prueba es un objeto JSON de texto con `type: audio_turn`, `audio_base64` con un archivo WAV, MP3, WebM u OGG completo y `mime` con el tipo correspondiente. El flujo contesta con `texto`, `audio_base64` y `audio_mime`. La versión revisada del Trigger convierte cada mensaje a texto y emite una ejecución por mensaje. Un stream binario continuo o cientos de fragmentos por segundo requieren un transporte/adaptador especializado y pruebas de carga; este borrador no conecta ni mantiene una sesión de transcripción Realtime.

El nodo WebSocket Response devuelve el mensaje al remitente mediante el identificador de la conexión. La versión revisada también devuelve el texto enviado en la salida del nodo: aunque este flujo solicita desactivar el guardado de ejecuciones, hay que verificar la configuración global de n8n, el modo cola, los logs y el almacenamiento de binarios antes de probar con datos sensibles. Las conexiones se administran en memoria del proceso. En modo cola o con varios workers no está verificado que el nodo de respuesta comparta el proceso del trigger.

Fuentes para la revisión de la versión 1.0.1: [código del trigger](https://app.unpkg.com/n8n-nodes-websocket@1.0.1/files/nodes/Websocket/Websocket.node.ts) · [documentación del paquete](https://app.unpkg.com/n8n-nodes-websocket@1.0.1/files/README.md).

El archivo de origen incluía WhatsApp, Evolution, Redis y subflujos ajenos a Medishi. No se copiaron credenciales, datos fijados, identificadores de instancia ni esos destinos.

Referencias: [Webhook n8n](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/) · [Transcribir en n8n](https://docs.n8n.io/integrations/builtin/app-nodes/n8n-nodes-langchain.openai/audio-operations/) · [OpenAI Realtime](https://developers.openai.com/api/docs/guides/realtime-transcription).
