# AgendaMe — API segura (avance Semana 7)

Backend en **Python + FastAPI** que implementa autenticación con JWT (doble token), autorización por roles, protección de rutas y buenas prácticas de seguridad, siguiendo el diseño definido previamente (secciones A–F) para el proyecto móvil AgendaMe.

## 1. Cómo ejecutarlo

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# Editar .env y generar una clave real:
python -c "import secrets; print(secrets.token_hex(32))"

uvicorn app.main:app --reload
```

- Documentación interactiva (Swagger/OpenAPI, generada automáticamente por FastAPI): `http://127.0.0.1:8000/docs`
- Esquema OpenAPI crudo: `http://127.0.0.1:8000/openapi.json`
- Colección Postman incluida: `AgendaMe.postman_collection.json`

## 2. Endpoints implementados

| Método | Ruta | Acceso | Descripción |
|---|---|---|---|
| POST | `/auth/registro` | Público | Crear cuenta |
| POST | `/auth/login` | Público | Iniciar sesión, entrega access + refresh token |
| POST | `/auth/refresh` | Público (requiere refresh token) | Renovar access token |
| GET | `/tareas` | Protegido | Listar tareas propias |
| POST | `/tareas` | Protegido | Crear tarea |
| PUT | `/tareas/{id}` | Protegido + propiedad | Actualizar tarea propia |
| DELETE | `/tareas/{id}` | Protegido + propiedad | Eliminar tarea propia |
| GET, POST | `/categorias` | Protegido | Categorías propias |
| POST | `/recordatorios` | Protegido | Crear recordatorio |
| GET | `/admin/usuarios` | Protegido, solo `administrador` | Listar todos los usuarios |
| PATCH | `/admin/usuarios/{id}/desactivar` | Protegido, solo `administrador` | Desactivar cuenta |

## 3. Autenticación y tokens

- **Access token:** 15 minutos de vigencia, payload `{sub, correo, rol, type: "access", iat, exp}`.
- **Refresh token:** 7 días, payload `{sub, type: "refresh", iat, exp}`. En la app móvil se guarda con `flutter_secure_storage`, nunca en `SharedPreferences` de texto plano.
- Firma con **HS256** y clave en `SECRET_KEY` (variable de entorno, nunca en el código).
- `POST /auth/refresh` valida que el token recibido sea de tipo `refresh` (rechaza un access token usado indebidamente) y rota el refresh token en cada renovación.

## 4. Roles y autorización

Dos roles, con dos capas de verificación (middleware/dependencias de FastAPI en `app/dependencies.py`):

1. **`get_current_user`** — autenticación: exige un access token válido. Token ausente, corrupto o expirado → **401**.
2. **`require_role([...])`** — autorización: exige que el rol del usuario esté en la lista permitida. Rol insuficiente → **403**.
3. Para tareas, además se valida **propiedad del recurso** (`_obtener_tarea_propia_o_404`): un `usuario_estandar` no puede editar/eliminar tareas de otro usuario aunque su token sea válido → **403**.

| Rol | Permisos |
|---|---|
| `usuario_estandar` | CRUD de sus propias tareas, categorías y recordatorios. No accede a datos de otros usuarios. |
| `administrador` | Todo lo anterior + listar todos los usuarios y desactivar cuentas (`/admin/*`). |

## 5. Contraseñas y datos sensibles

- Contraseñas con **bcrypt** vía `passlib` (`app/security.py`); nunca se guarda ni se registra la contraseña en texto plano.
- `SECRET_KEY`, credenciales de BD y demás secretos viven en `.env` (excluido en `.gitignore`), nunca en el repositorio ni en logs.
- En despliegue se recomienda servir la API detrás de **HTTPS** (TLS terminado en el proxy/hosting) y usar variables de entorno del proveedor (Render, Railway, etc.) para `SECRET_KEY` y `DATABASE_URL`.

## 6. Códigos de estado

| Situación | Código |
|---|---|
| Token ausente | 401 |
| Token inválido o expirado | 401 |
| Credenciales incorrectas en login | 401 |
| Token válido, rol o propiedad insuficiente | 403 |
| Recurso inexistente | 404 |
| Datos de entrada inválidos (correo, contraseña débil, campos faltantes) | 422 |
| Operación exitosa | 200 / 201 / 204 |

Todos los errores se devuelven en un formato JSON estandarizado: `{"detalle": "..."}` (ver manejadores de excepción en `app/main.py`).

## 7. Validaciones de datos

Implementadas con Pydantic en `app/schemas.py`:
- `correo`: formato de email válido (`EmailStr`).
- `password`: mínimo 8 caracteres, al menos una letra y un número.
- Campos obligatorios (`titulo`, `nombre`, `mensaje`, `fecha_hora`) y límites de longitud para evitar entradas vacías o desproporcionadas.

## 8. Pruebas realizadas

Suite automatizada en `tests/test_flujo_completo.py` (14 pruebas, todas pasando con `pytest`), que cubre:
registro exitoso, correo duplicado, contraseña débil rechazada, login correcto/incorrecto, acceso sin token, token inválido, **token expirado simulado**, creación/listado de tareas propias, edición de tarea de otro usuario (403), rol insuficiente en endpoint de administrador (403), acceso correcto de administrador, renovación de refresh token, y rechazo de un access token usado como refresh token.

Además, en `evidencias.txt` se registraron las peticiones y respuestas reales (`curl`) del flujo completo: registro, login correcto/incorrecto, acceso sin token (401), token inválido (401), creación y listado de tareas, acceso a `/admin/usuarios` con rol insuficiente (403) y con rol correcto (200), renovación de token, y edición de tarea ajena (403).

## 9. Pantallas de la app móvil que consumirán estos endpoints

- **Pantalla de registro/login:** `POST /auth/registro`, `POST /auth/login`. Los tokens recibidos se guardan en `flutter_secure_storage`.
- **Pantalla principal (lista de tareas):** `GET /tareas`, con refresco automático de token vía `POST /auth/refresh` cuando el access token expira (interceptor HTTP en el cliente Flutter).
- **Formulario de nueva tarea / edición:** `POST /tareas`, `PUT /tareas/{id}`.
- **Gestión de categorías:** `GET /categorias`, `POST /categorias`, usado en un selector dentro del formulario de tareas.
- **Recordatorios:** `POST /recordatorios`, vinculado opcionalmente a una tarea.
- **Panel de soporte técnico (solo administrador):** `GET /admin/usuarios`, `PATCH /admin/usuarios/{id}/desactivar`, visible únicamente si el rol decodificado del JWT es `administrador`.

## 10. Riesgos de seguridad identificados y mitigaciones

1. **Exposición de credenciales o secretos en el código/repositorio.**
   Mitigación: `SECRET_KEY` y `DATABASE_URL` solo en variables de entorno (`.env`, excluido del control de versiones); las contraseñas nunca se registran en logs ni se devuelven en las respuestas (`UsuarioOut` no incluye `password_hash`).

2. **Acceso no autorizado a recursos de otro usuario (IDOR).**
   Mitigación: cada operación sobre tareas/categorías/recordatorios filtra por `id_usuario` del token y, en tareas, se verifica explícitamente la propiedad del recurso antes de modificarlo o eliminarlo, devolviendo 403 en caso contrario.

3. **Uso indefinido de un token comprometido.**
   Mitigación: el access token vive solo 15 minutos; si es interceptado, la ventana de explotación es acotada. El refresh token se rota en cada uso y se almacena de forma segura en el dispositivo.

4. **Ataques de fuerza bruta o enumeración de usuarios en login/registro.**
   Mitigación (recomendada para siguiente iteración): limitar intentos de login por IP/usuario (rate limiting) y devolver siempre el mismo mensaje genérico ante correo inexistente o contraseña incorrecta (ya implementado: un solo mensaje "Correo o contraseña incorrectos" para ambos casos).

## 11. Uso de herramientas de inteligencia artificial

- **Herramienta empleada:** Claude (Anthropic), a través de la interfaz de chat.
- **Consultas realizadas:** generación del backend FastAPI (estructura de carpetas, modelos SQLAlchemy, esquemas Pydantic, JWT con doble token, middlewares de autenticación/autorización, manejo estandarizado de errores) a partir del documento de diseño de la Semana anterior (secciones A–F) y de los puntos exigidos por la guía de la Semana 7.
- **Resultados utilizados:** el código completo del backend (`app/`), la suite de pruebas (`tests/`), la colección Postman y este informe.
- **Modificaciones aplicadas:** ajuste de versión de `bcrypt` para compatibilidad con `passlib` en este entorno; corrección de la serialización de errores de validación (uso de `jsonable_encoder`) tras detectarse una falla en las pruebas automatizadas.
- **Verificaciones técnicas efectuadas:** se ejecutó la suite de 14 pruebas automatizadas (`pytest`, todas exitosas) y se realizaron pruebas manuales con `curl` contra el servidor real, registrando las respuestas en `evidencias.txt`, confirmando los códigos 401/403/200/201 esperados en cada caso.

## 12. Estructura del proyecto

```
agendame-backend/
├── app/
│   ├── main.py            # App FastAPI, manejadores de errores estandarizados
│   ├── config.py          # Variables de entorno
│   ├── database.py        # Conexión SQLAlchemy
│   ├── models.py           # Modelos: Usuario, Tarea, Categoria, Recordatorio
│   ├── schemas.py          # Validación Pydantic
│   ├── security.py         # Hash de contraseñas y JWT
│   ├── dependencies.py     # Middlewares de autenticación/autorización
│   └── routers/
│       ├── auth.py
│       ├── tareas.py
│       ├── categorias.py
│       ├── recordatorios.py
│       └── admin.py
├── tests/
│   └── test_flujo_completo.py
├── evidencias.txt                        # Evidencias reales de pruebas con curl
├── AgendaMe.postman_collection.json       # Colección Postman
├── openapi.json                          # Esquema OpenAPI generado por FastAPI
├── requirements.txt
├── .env.example
└── .gitignore
```

## Nota

Esta actividad corresponde al avance técnico de la Semana 7 (no calificable directamente); el trabajo aquí realizado sirve de base para la integración final del backend con la aplicación móvil Flutter del proyecto integrador.

---

# Semana 8 — Optimización del backend (caché, N+1, cola asíncrona)

## 1. Diagnóstico

Se identificaron dos puntos débiles en el backend construido en la Semana 7:

- **Operación costosa evitable:** en cada request a un endpoint protegido, `get_current_user` volvía a consultar la tabla `usuarios` para verificar que la cuenta siguiera activa, aunque el JWT ya trae `id`, `correo` y `rol` firmados. Esa consulta se repite en el 100% de los requests protegidos, la mayoría de las veces devolviendo el mismo resultado.
- **Riesgo de N+1:** al listar tareas junto con el nombre de su categoría (`tarea.categoria.nombre`), acceder a la relación sin precargarla dispara una consulta SQL adicional **por cada tarea** distinta de categoría. Con 8 tareas de 8 categorías distintas, esto son 1 (listar tareas) + 8 (una por categoría) = 9 consultas, en vez de 2.

Ambos se comprobaron con una instrumentación propia (`app/query_metrics.py`) que cuenta las consultas SQL reales ejecutadas por request y las expone en el encabezado `X-DB-Query-Count` de cada respuesta (además de `X-Response-Time-Ms`), visible directamente en Postman.

## 2. Caché (cache-aside) — `app/cache.py`

- Aplicado en **`GET /categorias`**: las categorías de un usuario cambian con poca frecuencia. Se cachean por **60 segundos** (TTL) con clave `categorias:usuario:{id}`.
- **Invalidación explícita:** `POST /categorias` borra la clave del usuario apenas se crea una categoría nueva, para no servir una lista desactualizada (evita el problema de datos "stale").
- Evidencia real (`evidencias_semana8.txt`, pasos 5-8):
  - 1ª llamada (MISS): `X-DB-Query-Count: 1`
  - 2ª llamada (HIT): `X-DB-Query-Count: 0`
  - Tras crear una categoría nueva: vuelve a ser `1` (dato fresco, ya con 9 categorías).

## 3. Corrección del problema N+1 — `GET /tareas/detalle`

Este endpoint tiene dos modos para poder **comparar antes/después** en la misma demo:

- `?modo=lento`: reproduce el N+1 (acceso perezoso a `tarea.categoria` sin precargar).
- `?modo=optimizado` (por defecto): usa **eager loading explícito** con `selectinload(Tarea.categoria)` — trae todas las categorías necesarias en **una segunda consulta agrupada**, sin importar cuántas tareas existan.

Evidencia real con 8 tareas de 8 categorías distintas (`evidencias_semana8.txt`, pasos 2-3):

| Modo | Consultas SQL (`X-DB-Query-Count`) |
|---|---|
| `lento` (antes) | **9** (1 + 8) |
| `optimizado` (después) | **2** (fijo, no crece con el número de tareas) |

Ambos modos devuelven exactamente el mismo contenido (verificado en el paso 4 de las evidencias): la optimización cambia el **cómo**, no el **qué**.

## 4. Tarea asíncrona (cola/worker) — `app/worker.py`

`POST /recordatorios` ya no espera a "enviar" la notificación del recordatorio (simulada con 2 segundos de demora) dentro del request:

1. Se guarda el recordatorio en la base de datos.
2. Se **encola** el trabajo de notificación (`queue.Queue` + hilo `worker` en segundo plano, iniciado en el `lifespan` de `app/main.py`).
3. El endpoint responde de inmediato (evidencia real: **0.024 s**) con un `id_trabajo_notificacion`.
4. `GET /recordatorios/trabajos/{id_trabajo}` permite consultar el avance: `pendiente` → `procesando` → `completado` (confirmado ~2s después en la evidencia).

Esta implementación no requiere infraestructura externa (Redis/RabbitMQ), por lo que corre en cualquier equipo. La interfaz (encolar/consultar estado) es la misma que se usaría con un sistema de colas real (Celery+Redis, RQ), por lo que migrar a esa arquitectura en producción no cambiaría el resto del código.

## 5. Lazy-loading vs. eager loading (justificación)

| Relación | Estrategia | Justificación |
|---|---|---|
| `Usuario.tareas` (y categorías/recordatorios) | **Lazy** (`lazy="select"`, por defecto) | `Usuario` se lee en *cada* request para autenticar. Si esta relación fuera eager, cada verificación de token traería también todas las tareas del usuario, aunque la mayoría de los endpoints no las necesiten en ese momento. |
| `Tarea.categoria` en `GET /tareas/detalle` | **Eager** (`selectinload`, aplicado puntualmente en la consulta) | Este endpoint específico **siempre** necesita el nombre de la categoría de cada tarea, por lo que traerlo en una sola consulta agrupada es más eficiente que N consultas perezosas. |

Se prefirió declarar las relaciones en `lazy="select"` a nivel de modelo (comportamiento seguro por defecto) y activar el eager loading **por consulta**, solo donde realmente se usa — en vez de marcar la relación como eager a nivel de modelo, lo que la haría costosa en endpoints que no la necesitan (como la autenticación).

## 6. Autenticación sin consultas redundantes

`get_current_user` (en `app/dependencies.py`) ya no consulta la base de datos en cada request:

- Se cachea el resultado de "¿el usuario `N` está activo?" por **30 segundos** (`usuario_activo:{id}`).
- En un HIT, el usuario se reconstruye directamente desde los datos ya firmados en el JWT (`id`, `correo`, `rol`), sin tocar la base de datos.
- Al desactivar una cuenta (`PATCH /admin/usuarios/{id}/desactivar`), se invalida la clave de inmediato, para no depender de que expire el TTL de 30s.

Evidencia real con un usuario recién logueado (`evidencias_semana8.txt`, paso 13):

| Request | Consultas SQL |
|---|---|
| 1º (MISS: primera verificación) | **2** (verificar usuario + listar tareas) |
| 2º (HIT: usuario ya en caché) | **1** (solo listar tareas) |

**Trade-off explícito:** con un TTL de 30s, una desactivación manual mediante `/admin` es inmediata (invalidación explícita), pero si el estado cambiara por otra vía sin pasar por ese endpoint, el efecto tardaría hasta 30s en notarse. Se consideró un balance razonable entre rendimiento y capacidad de revocación para este proyecto.

## 7. Pruebas realizadas

Suite `tests/test_semana8_optimizaciones.py` (6 pruebas automatizadas, todas pasando junto con las 14 de la Semana 7 = **20 pruebas en total**):

- El modo `lento` ejecuta más consultas que el `optimizado`, y ambos devuelven el mismo contenido.
- Segunda llamada a `/categorias` es HIT de caché (menos consultas que la primera).
- Crear una categoría invalida correctamente la caché (la siguiente lectura refleja el cambio).
- `POST /recordatorios` responde en menos de 1 segundo y el trabajo llega a `completado` tras esperar el procesamiento.
- Requests repetidos a un endpoint protegido no repiten la consulta de verificación de usuario.

Además, `evidencias_semana8.txt` contiene las peticiones y respuestas **reales** (con `curl`, encabezados `X-DB-Query-Count` y `X-Response-Time-Ms` incluidos) para poder mostrarlas directamente en el video o en Postman.

## 8. Comparación antes/después (resumen para el video)

| Operación | Antes | Después |
|---|---|---|
| Listar tareas con categoría (8 tareas, 8 categorías) | 9 consultas SQL | 2 consultas SQL |
| Leer categorías dos veces seguidas | 2 consultas SQL (1 y 1) | 2 consultas → 1 y 0 (segunda es HIT) |
| Crear un recordatorio | Bloquearía ~2s esperando "enviar" la notificación | Responde en ~0.02s; notificación se procesa en segundo plano |
| Verificar usuario en requests repetidos | 1 consulta extra en cada request | 1 consulta extra solo la primera vez cada 30s |

## Guía para grabar el video (Semana 8)

Sugerencia de estructura, usando lo ya preparado en este repositorio:

1. **Presentación breve del proyecto** (10-20s): AgendaMe, mostrar `README.md` y la estructura de `app/`.
2. **Mecanismo de autenticación** (ya cubierto en Semana 7): mostrar `POST /auth/login` en Swagger (`/docs`) o Postman, y explicar brevemente JWT de doble token.
3. **Diagnóstico**: mencionar la operación costosa (verificación de usuario en cada request) y el riesgo de N+1 (categoría por tarea).
4. **Demostración de caché**: en Postman/Swagger, ejecutar `GET /categorias` dos veces seguidas y mostrar en los encabezados de respuesta cómo `X-DB-Query-Count` baja de 1 a 0. Crear una categoría nueva y mostrar que la siguiente lectura vuelve a consultar la base de datos (invalidación).
5. **Demostración del N+1 corregido**: ejecutar `GET /tareas/detalle?modo=lento` y luego `?modo=optimizado`, mostrando la diferencia en `X-DB-Query-Count` (evidencia real: 9 vs 2).
6. **Demostración de la tarea asíncrona**: ejecutar `POST /recordatorios`, mostrar que responde casi al instante con un `id_trabajo_notificacion`, y luego consultar `GET /recordatorios/trabajos/{id_trabajo}` mostrando cómo pasa de `procesando` a `completado`.
7. **Código más relevante**: mostrar en el editor `app/cache.py`, el `selectinload` en `app/routers/tareas.py`, `app/worker.py`, y la caché en `app/dependencies.py`.
8. **Lazy vs eager loading**: mostrar los comentarios en `app/models.py` explicando por qué `Usuario.tareas` es lazy y por qué `Tarea.categoria` se vuelve eager solo en esa consulta puntual.
9. **Comparación antes/después**: mostrar la tabla resumen de este README o el archivo `evidencias_semana8.txt`.
10. **Dificultades encontradas** (sé honesto/a con lo que realmente te costó, por ejemplo): configurar el entorno virtual en Windows, entender la diferencia entre invalidar caché por clave vs por prefijo, o decidir el TTL adecuado para no comprometer la revocación de acceso.
11. Si el docente lo solicita: incluir el enlace al repositorio (subir este proyecto a GitHub/GitLab si aún no lo has hecho).

## Estructura actualizada del proyecto

```
agendame-backend/
├── app/
│   ├── main.py              # Middleware de métricas (X-DB-Query-Count), lifespan (arranca el worker)
│   ├── cache.py             # Caché cache-aside con TTL e invalidación explícita
│   ├── query_metrics.py     # Conteo de consultas SQL por request (evidencia N+1)
│   ├── worker.py            # Cola de trabajo (queue.Queue + hilo) para notificaciones async
│   ├── config.py / database.py / models.py / schemas.py / security.py / dependencies.py
│   └── routers/
│       ├── auth.py
│       ├── tareas.py         # Incluye GET /tareas/detalle (modo lento vs optimizado)
│       ├── categorias.py     # Incluye caché cache-aside
│       ├── recordatorios.py  # Incluye encolado async + consulta de estado
│       └── admin.py          # Invalida caché de usuario al desactivar
├── tests/
│   ├── conftest.py                       # BD de pruebas compartida
│   ├── test_flujo_completo.py            # Pruebas de la Semana 7 (auth, roles)
│   └── test_semana8_optimizaciones.py    # Pruebas de caché, N+1 y worker async
├── evidencias.txt                        # Evidencias Semana 7
├── evidencias_semana8.txt                # Evidencias Semana 8 (antes/después)
├── capturar_evidencias.sh / capturar_evidencias_semana8.sh
├── AgendaMe.postman_collection.json      # Incluye los nuevos endpoints
├── openapi.json
├── requirements.txt
├── .env.example
└── .gitignore
```
