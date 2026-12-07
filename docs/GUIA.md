# Guía de requisitos, arquitectura e infraestructura

**Cambio de alcance:** la base de datos será Supabase PostgreSQL y el despliegue será en Coolify. SMS y Cloudflare R2 siguen fuera del alcance. El acceso previsto es con Google. La aplicación se organiza por funcionalidades y capas.

## Alcance y supuestos

Medishi es un MVP independiente de pruebas para pacientes de una IPS en Colombia. Existe un sistema clínico previo, cuya API, mecanismos de identidad, contratos y documentación aún no están disponibles; su integración queda para una etapa posterior. Este repositorio es un prototipo y no sustituye ese sistema. El logo fue suministrado por el usuario.

## Requisitos funcionales

1. Acceso por cuenta Google previamente vinculada al paciente mediante identificación confiable; cierre de sesión y recuperación. Deben definirse menores, representantes, bloqueo y revocación.
2. Consultar perfil, historia clínica y documentos únicamente propios, después de la integración y verificación de identidad con la IPS.
3. Consultar disponibilidad, reservar y cancelar citas con reglas de la IPS, zona `America/Bogota`, prevención de doble reserva, confirmación y recordatorios.
4. En una sesión de orientación, informar alcance y emergencias, solicitar consentimiento informado y permisos de micrófono y cámara, con opción de no continuar. El permiso del dispositivo no reemplaza el consentimiento clínico y de tratamiento de datos. La vista de cámara requiere un dispositivo compatible y los permisos del sistema.
5. ElevenLabs para voz, con URL de sesión temporal creada por la API; el procesamiento con OpenAI es una integración posterior. Solo se habilitará con contratos, evaluación de privacidad y configuración del agente aprobados. El resultado es un borrador para revisión por un profesional; no genera ni firma órdenes reales automáticamente.
6. FCM para recordatorios y avisos sin información clínica sensible en la carga visible. La integración está pendiente.
7. Accesibilidad, consentimiento versionado, preferencias de notificaciones y trazabilidad. Pantallas de carga, vacío, error y fallo de red.

## Arquitectura por funcionalidades y capas

```mermaid
flowchart LR
  App[Flutter] -->|HTTPS + token| API[FastAPI / Pydantic / Uvicorn]
  API --> Features[Autenticación, citas, historia, orientación y perfil]
  Features --> Layers[Presentación, aplicación, dominio e infraestructura]
  Layers --> DB[(PostgreSQL Supabase TLS)]
  Layers --> IPS[Sistema existente IPS]
  Layers --> FCM[Firebase Cloud Messaging]
  Layers --> Voice[ElevenLabs y OpenAI]
```

Cada funcionalidad agrupa sus capas. El dominio no depende de HTTP ni de proveedores. REST atiende las solicitudes de Flutter; los webhooks reciben eventos entrantes y las llamadas REST salientes invocan a los proveedores. La firma, caducidad, idempotencia y pertenencia del evento deben verificarse antes de utilizar su contenido. Ver [arquitectura](ARQUITECTURA_FUNCIONAL.md).

## Servicios y configuración

| Servicio | Uso | Situación |
|---|---|---|
| API Python | FastAPI, Pydantic y Uvicorn | Prototipo funcional |
| PostgreSQL Supabase | Datos de aplicación | Configuración por URL y CA, requiere cuenta y prueba real |
| Sistema IPS | Fuente autorizada de historia, agenda y órdenes | Contrato pendiente |
| ElevenLabs + OpenAI | Voz y procesamiento | Diseño pendiente, no operativo |
| Firebase Cloud Messaging | Push Android/iOS | Diseño pendiente, requiere proyecto y APNs en iOS |
| Coolify | Despliegue Docker | Archivos base, sin despliegue realizado |

Use `.env.example` como inventario y configure las variables de producción en Coolify. Descargue la CA desde el panel de Supabase, móntela en el contenedor y configure `DATABASE_URL=postgresql+psycopg://USUARIO:CLAVE@HOST:PUERTO/DB?sslmode=verify-full&sslrootcert=/run/secrets/supabase-ca.pem`. Codifique los caracteres especiales de la URL. Para el pooler en modo transacción establezca `POSTGRES_POOL_MODE=transaction`; en modo sesión use `session`. El nombre del host y la CA deben coincidir con el endpoint elegido. [Conexión a Supabase](https://supabase.com/docs/guides/database/connecting-to-postgres) · [Sentencias preparadas](https://supabase.com/kb/troubleshooting/disabling-prepared-statements-qL8lEL).

## Seguridad y requisitos clínicos

- TLS externo y a base de datos; contraseñas seguras, rotación de JWT y aislamiento de secretos; autorización por paciente en cada consulta; auditoría inmutable y supervisada sin registrar tokens ni información clínica.
- La base actual carece de limitación distribuida, revocación de sesiones, auditoría completa, recuperación, rotación de claves, administración de roles, gestión de consentimiento, políticas de retención y hardening; implementarlos y verificarlos antes de usar datos reales.
- No usar la IA como servicio de emergencias ni como sustituto de un profesional. Definir rutas de emergencia, revisión humana de órdenes, fallos de proveedores, consentimiento, supervisión clínica y pruebas de seguridad antes de activarla. No enviar información sensible a proveedores hasta firmar acuerdos y validar región, subprocesadores, retención y transferencias.
- Para Colombia revisar con asesoría y responsable clínico la regulación vigente, incluyendo [historia clínica](https://normograma.supersalud.gov.co/compilacion/docs/resolucion_minsalud_r1995_99.htm), [telemedicina y consentimiento](https://www.minsalud.gov.co/normatividad_nuevo/resoluci%C3%B3n%20no.%202654%20del%202019.pdf) y protección de datos. La guía no certifica cumplimiento legal.

## Infraestructura y despliegue

El servidor de 4 GB requiere una prueba de carga para dimensionar procesos, memoria y conexiones. En Coolify use el Dockerfile o `compose.coolify.yaml`, configure las variables, el dominio HTTPS y el montaje de la CA, y verifique `/health/live`. Las migraciones se ejecutan explícitamente como tarea separada antes de abrir tráfico. [Coolify Dockerfile](https://coolify.io/docs/applications/builds/dockerfile).

El comando `backend.bootstrap` aplica las migraciones de Alembic. Antes de ejecutarlas en un entorno real, realizar un respaldo y probar su restauración y la migración en un entorno equivalente. No ejecutar seed en producción. Ver [contrato CRUD](CRUD.md).

## Ciclos de diseño e ingeniería

1. Descubrir: validar flujos con pacientes y personal clínico; documentar sistema IPS y reglas.
2. Diseñar: prototipo visual, estados y accesibilidad; validar con usuarios y corregir.
3. Construir: contratos, adaptadores, pruebas unitarias e integración con proveedores en sandbox.
4. Verificar: autorización cruzada, doble reserva, caducidad de sesión, amenazas, carga, recuperación y accesibilidad; validar funcionalmente con IPS.
5. Piloto: datos sintéticos, aprobación clínica/legal y despliegue controlado; observar métricas y repetir el ciclo. La salida real requiere revisión de seguridad, cumplimiento, interoperabilidad y aceptación de la IPS.

## Contratos pendientes de la IPS

API o estándar soportado, sandbox, autenticación, identificadores y vinculación de pacientes, disponibilidad, reservas, cancelaciones, historia y documentos, catálogo de órdenes, estado y autoría de revisión clínica, eventos, límites, auditoría y acuerdos. Definir si la IPS sigue siendo fuente de verdad: el diseño lo presume.
