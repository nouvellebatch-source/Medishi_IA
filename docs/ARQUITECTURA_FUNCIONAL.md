# Arquitectura funcional de Medishi

La API es un monolito organizado por funcionalidades. Cada funcionalidad mantiene presentación REST, casos de uso, reglas de dominio e infraestructura cuando corresponda. Un módulo común proporciona configuración, base de datos y autenticación compartida. El código anterior sigue siendo compatible durante la migración.

```text
Flutter
   │ HTTPS y JWT
   ▼
FastAPI · REST y webhooks
   ├── autenticación     Google y sesiones
   ├── citas             especialidades, profesionales, horarios y reservas
   ├── historia          registros y recetas
   ├── perfil            datos y preferencias
   └── orientación       consentimiento, voz, resumen y revisión
           ├── presentación     contratos REST y recepción de eventos
           ├── aplicación        casos de uso y autorización
           ├── dominio           reglas y estados
           └── infraestructura   persistencia y proveedores
   │
   ├── PostgreSQL de Supabase · TLS
   ├── OpenAI · llamadas API desde el servidor
   ├── ElevenLabs · voz y eventos entrantes autenticados
   └── Firebase · avisos, integración pendiente
```

## Flujo de orientación previsto

1. El paciente inicia una sesión en Flutter y acepta el alcance, el uso de proveedores, la cámara y el micrófono. La cámara se activa desde una acción explícita y se libera cuando se cierra o interrumpe la pantalla.
2. La API autentica al paciente, registra el consentimiento y crea una sesión de orientación asociada a su identidad. La captura y transporte de voz requieren una sesión con soporte en tiempo real; REST y webhooks por sí solos no garantizan audio bidireccional continuo.
3. La voz se transcribe y OpenAI elabora un resumen y posibles orientaciones en un formato validable. La salida explica incertidumbre, no determina un diagnóstico confirmado y se presenta como información pendiente de valoración profesional. El protocolo de urgencias y los criterios de derivación requieren validación clínica.
4. Las especialidades, los médicos y los horarios se consultan en la agenda de la API. La disponibilidad y una reserva no se generan desde el modelo, y se verifican de nuevo al confirmar.
5. Un webhook de ElevenLabs se procesa solo después de verificar firma y marca temporal con el secreto del proveedor. El evento debe vincularse a una sesión previamente autorizada, rechazarse si no corresponde y procesarse de manera idempotente. Las llamadas API a OpenAI y ElevenLabs son salientes; los webhooks notifican eventos entrantes. La API coordina el flujo directamente y no requiere n8n.

## Supabase y Coolify

El entorno de pruebas de Medishi usa PostgreSQL de Supabase mediante el pooler compartido `aws-1-us-west-2.pooler.supabase.com:5432` en modo sesión. La API usa `sslmode=verify-full` y verifica el nombre del servidor con la CA montada en el contenedor. El perfil está en `.env.example`. Flutter consume FastAPI. Las tablas del MVP en PostgreSQL tienen acceso restringido para los roles de la Data API por la migración 0005.

`compose.coolify.yaml` monta en solo lectura el certificado del servidor indicado por `SUPABASE_CA_HOST_PATH` en `/run/secrets/supabase-ca.pem`. Configure el dominio HTTPS y las variables `DATABASE_URL`, `JWT_SECRET` y `GOOGLE_WEB_CLIENT_ID`. `python -m backend.bootstrap --check` comprueba la conexión y la revisión instalada sin escribir. Tras verificar el destino de pruebas y el respaldo cuando corresponda, ejecute `python -m backend.bootstrap` como operación separada y repita la comprobación. El endpoint `/health/live` comprueba que el proceso responde, mientras que el comando comprueba el estado de la base.

Fuentes: [Supabase PostgreSQL](https://supabase.com/docs/guides/database/connecting-to-postgres) · [Certificados SSL](https://supabase.com/docs/guides/platform/ssl-enforcement) · [Coolify Docker](https://coolify.io/docs/applications/builds/dockerfile) · [Webhooks ElevenLabs](https://elevenlabs.io/docs/eleven-agents/workflows/post-call-webhooks).

## Estado del proyecto

La app Flutter dispone de pantallas de demostración con la identidad Medishi. Las llamadas reales a OpenAI y ElevenLabs, la comunicación de audio en vivo, las credenciales, la integración con la IPS, el consentimiento completo y el despliegue necesitan configuración y verificación adicionales. No conectar datos reales hasta completar controles clínicos, seguridad y pruebas de extremo a extremo.
