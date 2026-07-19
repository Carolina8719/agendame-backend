import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .database import Base, engine
from .routers import auth, tareas, categorias, recordatorios, admin
from .worker import iniciar_worker
from .query_metrics import iniciar_conteo, obtener_conteo

# Crea las tablas si no existen (para un entorno de desarrollo simple).
# En producción se recomienda usar migraciones, p. ej. Alembic.
Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Inicia el hilo trabajador que procesa notificaciones de recordatorios
    # de forma asíncrona (Semana 8, punto 4).
    iniciar_worker()
    yield


app = FastAPI(
    title="AgendaMe API",
    description="API REST del proyecto móvil AgendaMe: gestión de tareas, "
                 "categorías y recordatorios, con autenticación JWT y roles.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def medir_desempeno(request: Request, call_next):
    """Agrega dos encabezados de EVIDENCIA a cada respuesta, para poder
    comparar el comportamiento antes/después de las optimizaciones
    directamente desde Postman, sin herramientas externas:

    - X-DB-Query-Count: número de consultas SQL ejecutadas durante el request.
    - X-Response-Time-Ms: tiempo total de procesamiento del request, en ms.
    """
    iniciar_conteo()
    inicio = time.perf_counter()
    respuesta = await call_next(request)
    duracion_ms = (time.perf_counter() - inicio) * 1000
    respuesta.headers["X-DB-Query-Count"] = str(obtener_conteo())
    respuesta.headers["X-Response-Time-Ms"] = f"{duracion_ms:.2f}"
    return respuesta


@app.exception_handler(StarletteHTTPException)
async def manejador_http_exception(request: Request, exc: StarletteHTTPException):
    """Respuesta JSON estandarizada para todos los errores HTTP (401, 403, 404, etc.)."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detalle": exc.detail},
    )


@app.exception_handler(RequestValidationError)
async def manejador_validacion(request: Request, exc: RequestValidationError):
    """Respuesta JSON estandarizada para errores de validación de datos (422)."""
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detalle": "Error de validación", "errores": jsonable_encoder(exc.errors())},
    )


app.include_router(auth.router)
app.include_router(tareas.router)
app.include_router(categorias.router)
app.include_router(recordatorios.router)
app.include_router(admin.router)


@app.get("/", tags=["Salud"])
def raiz():
    """Endpoint público simple para verificar que el servicio está activo."""
    return {"servicio": "AgendaMe API", "estado": "activo"}
