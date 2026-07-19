"""
Instrumentación para contar cuántas consultas SQL se ejecutan durante un
request. Se usa como EVIDENCIA para comparar el comportamiento antes/después
de corregir el problema N+1 (Semana 8, punto 8: comparar una operación antes
y después de la optimización).

Funciona escuchando el evento `before_cursor_execute` de SQLAlchemy y
acumulando un contador en una variable de contexto por request, expuesto
luego como encabezado HTTP `X-DB-Query-Count` (ver middleware en app/main.py).
"""
from contextvars import ContextVar
from sqlalchemy import event
from sqlalchemy.engine import Engine

_contador_actual: ContextVar[list] = ContextVar("contador_actual", default=None)


def iniciar_conteo() -> None:
    _contador_actual.set([0])


def obtener_conteo() -> int:
    contador = _contador_actual.get()
    return contador[0] if contador else 0


@event.listens_for(Engine, "before_cursor_execute")
def _contar_query(conn, cursor, statement, parameters, context, executemany):
    contador = _contador_actual.get()
    if contador is not None:
        contador[0] += 1
