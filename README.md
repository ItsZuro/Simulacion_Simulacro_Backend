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


## Cuentas para la web y el launcher

Configurar AUTH_JWT_SECRET con un secreto aleatorio independiente de las otras claves:
`python -c "import secrets; print(secrets.token_urlsafe(48))"`.
Por defecto, las rutas de cuentas estan deshabilitadas si falta el secreto.
AUTH_PUBLIC_REGISTRATION=false mantiene cerrado el registro publico hasta habilitarlo.
AUTH_ACCESS_MINUTES=30 define la duracion del JWT; el cierre de sesion lo revoca en la base.
AUTH_ACCOUNT_EVALUATION=false bloquea nuevas evaluaciones desde cuentas hasta habilitarlas.
AI_ACCOUNT_DAILY_LIMIT=3 limita los intentos por cuenta y dia UTC, ademas del limite global AI_DAILY_LIMIT.

Despues de aplicar las migraciones, crear un administrador desde una terminal confiable:
`python -m app.create_account administrador --role admin`.
La contrasena se pide sin mostrarla. Usar una conexion a la base correcta y no publicar .env.
Para pruebas cerradas, crear tambien una cuenta con --role participant.

- POST /api/v1/auth/register: username, password (12-128 caracteres; no recibe rol).
- POST /api/v1/auth/login: username, password; devuelve access_token, expires_in y account.
- GET /api/v1/auth/me y POST /api/v1/auth/logout: Authorization: Bearer <token>.
- GET /api/v1/me/sessions, /me/sessions/{id}, /me/sessions/{id}/events y /me/sessions/{id}/evaluation:
  solo los datos propios; POST /me/sessions/{id}/evaluation solicita una evaluacion si esta habilitada.
- POST /api/v1/me/training-sync: mismo payload de Unity, pero requiere Bearer y el participant_id
  y alias deben coincidir con la cuenta autenticada.
- GET /api/v1/admin/participants, /admin/sessions y detalles/eventos/evaluacion: solo administradores.

Las rutas existentes protegidas por las claves de operador se conservan para Unity de escritorio
en la demostracion. No distribuir esas claves ni incluirlas en un instalador o variable VITE_.
Las sesiones antiguas no se adjudican automaticamente a las nuevas cuentas; su asociacion
requiere una migracion verificada por un operador.
La telemetria enviada desde un cliente es declarativa, no prueba certificada del comportamiento real.
El JWT no se renueva automaticamente; el usuario debe volver a iniciar sesion al expirar.
Los limites de acceso basicos en base de datos protegen contra intentos repetidos, pero antes
de abrir el registro al publico deben revisarse proteccion de abuso distribuido, recuperacion de
cuentas, privacidad, verificacion de identidad si procede y almacenamiento seguro de tokens.


### Launcher / Unity PC y PCVR
POST /api/v1/auth/game-token, con Bearer de cuenta, devuelve un JWT de audiencia cebe-training,
participant_id, username y expires_in. Solo permite POST /api/v1/me/training-sync y POST
/api/v1/me/sessions/{id}/evaluation; no permite consultar historiales, administración, emitir otros
tokens ni cerrar sesiones. Hereda expiración y revocación de la sesión de cuenta. No requiere migraciones.
El token no debe persistirse; reingresar al launcher y abrir Unity de nuevo si vence.
La evaluación de cuenta requiere AUTH_ACCOUNT_EVALUATION=true y respeta ambas cuotas.
