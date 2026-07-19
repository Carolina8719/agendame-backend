"""
Cola de trabajo (worker) para procesamiento ASÍNCRONO de recordatorios.

Justificación: notificar un recordatorio (por ejemplo, armar y "enviar" una
notificación push/correo) es una operación que puede tardar y que NO necesita
bloquear la respuesta HTTP al cliente. En vez de hacerlo dentro del request
(síncrono), el endpoint POST /recordatorios solo encola el trabajo y responde
de inmediato (202 Accepted); un hilo trabajador (worker) en segundo plano
toma los trabajos de la cola y los procesa de forma independiente.

Esto se implementa con `queue.Queue` + un hilo daemon, sin infraestructura
externa, para que el proyecto funcione en cualquier equipo sin instalar
Redis/RabbitMQ. La interfaz (encolar un trabajo, consultar su estado) es la
misma que se usaría con un sistema real de colas (Celery + Redis, RQ, etc.),
por lo que migrar a esa arquitectura en producción no cambiaría el resto
del código, solo la implementación interna de este módulo.
"""
import queue
import threading
import time
import uuid
from datetime import datetime

_cola: "queue.Queue[dict]" = queue.Queue()

# Estado de cada trabajo en memoria: pendiente -> procesando -> completado
_estado_trabajos: dict[str, dict] = {}
_lock = threading.Lock()


def encolar_notificacion_recordatorio(id_recordatorio: int, mensaje: str) -> str:
    """Encola el envío de la notificación de un recordatorio y devuelve un id de trabajo."""
    id_trabajo = str(uuid.uuid4())
    with _lock:
        _estado_trabajos[id_trabajo] = {
            "estado": "pendiente",
            "id_recordatorio": id_recordatorio,
            "creado_en": datetime.utcnow().isoformat(),
        }
    _cola.put({"id_trabajo": id_trabajo, "id_recordatorio": id_recordatorio, "mensaje": mensaje})
    return id_trabajo


def consultar_estado_trabajo(id_trabajo: str) -> dict | None:
    with _lock:
        return _estado_trabajos.get(id_trabajo)


def _procesar_trabajo(trabajo: dict) -> None:
    id_trabajo = trabajo["id_trabajo"]
    with _lock:
        _estado_trabajos[id_trabajo]["estado"] = "procesando"

    # Simulación de una operación costosa (armar/enviar la notificación real
    # tomaría tiempo: llamar a un proveedor de push notifications, plantillas, etc.)
    time.sleep(2)

    with _lock:
        _estado_trabajos[id_trabajo]["estado"] = "completado"
        _estado_trabajos[id_trabajo]["completado_en"] = datetime.utcnow().isoformat()


def _bucle_worker() -> None:
    while True:
        trabajo = _cola.get()
        try:
            _procesar_trabajo(trabajo)
        finally:
            _cola.task_done()


def iniciar_worker() -> None:
    """Arranca el hilo trabajador en segundo plano (se llama una vez al iniciar la app)."""
    hilo = threading.Thread(target=_bucle_worker, daemon=True, name="worker-recordatorios")
    hilo.start()
