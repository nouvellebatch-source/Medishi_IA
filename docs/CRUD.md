# Datos y operaciones del MVP

El esquema versionado utiliza SQLAlchemy y Alembic. El entorno Supabase de Medishi usa el pooler de sesión en el puerto 5432. Configure `DATABASE_URL` con `postgresql+psycopg://...`, `sslmode=verify-full` y `sslrootcert=/ruta/ca.pem`. Use `python -m backend.bootstrap --check` para comprobar la conexión y la versión instalada sin escribir en la base. La revisión 0005 activa RLS por defecto y revoca el acceso de los roles de la Data API a las tablas del MVP en PostgreSQL. La API de Medishi mantiene acceso mediante el rol propietario de las tablas en este entorno de pruebas. [Conexión a Supabase](https://supabase.com/docs/guides/database/connecting-to-postgres) · [Controles de la Data API](https://supabase.com/docs/guides/api/securing-your-api).

Las migraciones están en `backend/migrations/versions/`. Ejecute `python -m backend.bootstrap` para aplicarlas. En una base con las dos tablas del prototipo anterior, la primera revisión identifica el esquema y la segunda conserva las reservas existentes. Tome un respaldo y compruebe la restauración antes de migrar una base con datos importantes. `python -m backend.seed` genera datos solo en desarrollo.

Para una instalación inicial desde el editor SQL de Supabase, `backend/migrations/supabase-inicial.sql` crea el esquema hasta la revisión indicada en el propio archivo en una transacción. Verifique antes que el esquema `public` esté vacío. Para instalaciones con tablas existentes use el flujo de Alembic.

| Recurso | Crear | Consultar | Actualizar | Eliminar o cancelar |
|---|---|---|---|---|
| Pacientes | Semilla de pruebas | `GET /v1/me` | Pendiente | Pendiente |
| Especialidades | Semilla | `GET /v1/specialties` | Pendiente | Pendiente |
| Profesionales | Semilla | `GET /v1/professionals?specialty_id=pediatria` | Pendiente | Pendiente |
| Horarios | Semilla | `GET /v1/slots?professional_id=demo-01` | Pendiente | Pendiente |
| Citas | `POST /v1/appointments` | `GET /v1/appointments` y detalle | Pendiente reprogramación | `POST /v1/appointments/{id}/cancel` |
| Historia y recetas | Semilla | `GET /v1/clinical-records` y `GET /v1/prescriptions`, con detalle propio | Pendiente | Pendiente |
| Preferencias | `PUT /v1/me/privacy` | `GET /v1/me/privacy` | `PUT /v1/me/privacy` | Pendiente |
| Orientación | `POST /v1/orientation/sessions` y `POST /v1/orientation/sessions/{id}/draft` | `GET /v1/orientation/sessions/{id}/draft` | Webhook firmado de ElevenLabs | Pendiente |
| Google Calendar | `GET /v1/appointments/{id}/calendar/google?duration_minutes=30` genera enlace para cita propia | Persona revisa y guarda en Google | Sin sincronización automática | Sin sincronización automática |

Las rutas protegidas usan el paciente de la sesión y filtran sus citas y documentos. La reserva bloquea la franja mediante una actualización condicional y una restricción de cita activa. La cancelación libera el horario y conserva la cita cancelada.

El catálogo ofrece 30 especialidades y 30 nombres ficticios, incluyendo Pediatría. Las denominaciones toman como referencia las especialidades del [Hospital Universitario de Santander](https://hus.gov.co/47_especialidades_subespecialidades_en_el_area_de_consulta_externa/) y el [listado del Ministerio de Educación](https://www.mineducacion.gov.co/1780/articles-403336_Documento_01.pdf). La disponibilidad real y los profesionales deben ser suministrados por la IPS.

Este corte proporciona las operaciones del paciente indicadas en la tabla. La administración completa de profesionales, franjas, documentos y órdenes queda en el tablero. El flujo de permisos clínicos, auditoría, revocación y controles distribuidos sigue pendiente antes de usar datos reales.

El webhook guarda la transcripción firmada de ElevenLabs. El paciente confirma por separado el procesamiento por OpenAI. El borrador estructurado se guarda para revisión profesional. Hasta que exista esa revisión, la pantalla presenta fragmentos literales del paciente y horarios disponibles, no las posibles causas generadas por el modelo. La disponibilidad se consulta de nuevo al cargar el resultado y la reserva verifica el conflicto. La cita de Calendar es una copia que la persona decide guardar y no se actualiza con una cancelación posterior.
