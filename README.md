# CEBE - Backend del simulador de emergencias

API REST para registrar entrenamientos Desktop/VR, eventos y evaluaciones educativas con IA.
FastAPI, SQLAlchemy, PostgreSQL, Alembic, OpenAI y Docker.

## Desarrollo local (Neon)

1. Crear un entorno virtual de Python 3.12 e instalar `pip install -r requirements.txt`.
2. Copiar `.env.example` a `.env` y configurar DATABASE_URL (PostgreSQL con psycopg), claves y modelo.
3. Generar dos secretos distintos mediante `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
4. Ejecutar `python -m pytest -q` y `python -m alembic upgrade head`.
5. Ejecutar `python -m uvicorn app.main:app --reload` y abrir http://127.0.0.1:8000/docs.

No publicar .env. Las pruebas HTTP usan SQLite aislado y un proveedor IA simulado.

## API

- GET /health: comprobación de vida.
- GET /health/db: comprobación de conectividad.
- /api/v1/participants, /api/v1/sessions y /api/v1/sessions/{id}/events: enviar X-Training-Key.
- PATCH /api/v1/sessions/{id}/finish: enviar X-Training-Key.
- POST y GET /api/v1/sessions/{id}/evaluation: enviar X-Evaluation-Key.

En Swagger, Authorize permite configurar las dos claves. El evaluador reserva una solicitud por intento
en PostgreSQL (día UTC), no repite evaluaciones completadas y no realiza reintentos automáticos.
El límite no equivale a un presupuesto monetario. El puntaje es una regla educativa provisional.

## Docker

Con Docker Desktop en ejecución, detener primero cualquier Uvicorn local en el puerto 8000.
Ejecutar `docker compose up --build -d` y `docker compose logs -f api`.
Compose utiliza PostgreSQL local, no Neon, y conserva datos en el volumen cebe_pgdata.
`docker compose down` detiene los servicios sin borrar el volumen.
No ejecutar `down -v` salvo que se desee borrar la base local.

## Despliegue

Construir el Dockerfile como servicio web de una sola réplica. Configurar APP_ENV=production,
DEBUG=false, DATABASE_URL de Neon, OPENAI_API_KEY, OPENAI_MODEL, AI_DAILY_LIMIT,
TRAINING_API_KEY, EVALUATION_API_KEY y CORS_ORIGINS como lista JSON de orígenes autorizados.
Las claves privadas deben ser diferentes y de al menos 32 caracteres.
El contenedor aplica las migraciones al arrancar y escucha en PORT (8000 por defecto).
Usar /health como health check y comprobar /health/db por separado.
No incluir claves privadas en el frontend estático ni en builds Unity distribuidas públicamente:
usar credenciales configuradas por operador o un intermediario autenticado.
La autenticación por clave compartida es para una demo controlada, no reemplaza cuentas y autorización por usuario.


## Integracion Unity PC / VR

POST /api/v1/training-sync con X-Training-Key registra participante, sesion finalizada y eventos
en una transaccion. El mismo UUID y payload se pueden reenviar sin duplicar registros.
La magnitud simulada admite 4-12; incendio envia 0 y se almacena NULL.
POST /api/v1/training-sync/{session_id}/evaluation permite solicitar una evaluacion
con la clave de entrenamiento solo si UNITY_AUTO_EVALUATE=true. Por defecto esta desactivado.
El limite diario y la reutilizacion de evaluaciones se mantienen. No entregar las claves de
OpenAI ni del evaluador a Unity. La clave de entrenamiento es para operadores de la demo.
