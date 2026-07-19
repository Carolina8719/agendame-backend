"""
Pruebas de las optimizaciones de la Semana 8:
- Corrección del problema N+1 (comparación de X-DB-Query-Count).
- Caché cache-aside en /categorias (hit/miss e invalidación).
- Tarea asíncrona (cola/worker) para notificaciones de recordatorios.
- Autenticación optimizada (menos consultas redundantes en requests repetidos).
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

from app.main import app

# Se usa como context manager para que se disparen los eventos de "lifespan"
# (arranque del worker en segundo plano); si no, el hilo trabajador nunca inicia.
client = TestClient(app)
client.__enter__()


@pytest.fixture(scope="module", autouse=True)
def cerrar_cliente_al_final():
    yield
    client.__exit__(None, None, None)


def registrar_y_loguear(correo, password="Clave1234", rol="usuario_estandar"):
    client.post("/auth/registro", json={"correo": correo, "password": password, "rol": rol})
    r = client.post("/auth/login", json={"correo": correo, "password": password})
    return r.json()["access_token"]


# ---------- N+1 ----------

def test_modo_lento_ejecuta_mas_consultas_que_optimizado():
    token = registrar_y_loguear("n1@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Categorías DISTINTAS para cada tarea: así el modo "lento" debe disparar
    # una consulta de categoría por cada tarea (identity map de SQLAlchemy
    # evitaría la repetición si todas compartieran la misma categoría).
    for i in range(5):
        cat = client.post("/categorias", json={"nombre": f"Categoria {i}"}, headers=headers).json()
        client.post(
            "/tareas",
            json={"titulo": f"Tarea {i}", "id_categoria": cat["id"]},
            headers=headers,
        )

    r_lento = client.get("/tareas/detalle?modo=lento", headers=headers)
    r_optimo = client.get("/tareas/detalle?modo=optimizado", headers=headers)

    consultas_lento = int(r_lento.headers["X-DB-Query-Count"])
    consultas_optimo = int(r_optimo.headers["X-DB-Query-Count"])

    assert r_lento.status_code == 200
    assert r_optimo.status_code == 200
    # El modo lento debe hacer notablemente más consultas (1 + N) que el
    # optimizado (2, sin importar cuántas tareas haya).
    assert consultas_lento > consultas_optimo
    assert consultas_lento >= 5  # al menos 1 tarea + 5 categorías


def test_ambos_modos_devuelven_el_mismo_contenido():
    token = registrar_y_loguear("n2@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    cat = client.post("/categorias", json={"nombre": "Trabajo"}, headers=headers).json()
    client.post("/tareas", json={"titulo": "Reunion", "id_categoria": cat["id"]}, headers=headers)

    lento = client.get("/tareas/detalle?modo=lento", headers=headers).json()
    optimo = client.get("/tareas/detalle?modo=optimizado", headers=headers).json()
    assert lento == optimo
    assert lento[0]["categoria_nombre"] == "Trabajo"


# ---------- Caché cache-aside ----------

def test_categorias_segunda_llamada_es_hit_de_cache():
    token = registrar_y_loguear("cache1@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/categorias", json={"nombre": "Salud"}, headers=headers)

    r1 = client.get("/categorias", headers=headers)  # MISS: consulta la BD y cachea
    consultas_miss = int(r1.headers["X-DB-Query-Count"])

    r2 = client.get("/categorias", headers=headers)  # HIT: debería venir de caché
    consultas_hit = int(r2.headers["X-DB-Query-Count"])

    assert r1.json() == r2.json()
    assert consultas_hit < consultas_miss


def test_crear_categoria_invalida_la_cache():
    token = registrar_y_loguear("cache2@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    client.post("/categorias", json={"nombre": "Ocio"}, headers=headers)
    lista_1 = client.get("/categorias", headers=headers).json()
    assert len(lista_1) == 1

    # Crear una nueva categoría debe invalidar la caché explícitamente.
    client.post("/categorias", json={"nombre": "Estudio"}, headers=headers)
    lista_2 = client.get("/categorias", headers=headers).json()
    assert len(lista_2) == 2  # si la caché no se invalidara, seguiría mostrando 1


# ---------- Tarea asíncrona (cola/worker) ----------

def test_crear_recordatorio_responde_de_inmediato_y_procesa_en_segundo_plano():
    token = registrar_y_loguear("async1@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    inicio = time.perf_counter()
    r = client.post(
        "/recordatorios",
        json={"mensaje": "Tomar agua", "fecha_hora": "2026-08-01T09:00:00"},
        headers=headers,
    )
    duracion = time.perf_counter() - inicio

    assert r.status_code == 201
    datos = r.json()
    assert datos["id_trabajo_notificacion"] is not None
    # El endpoint no debe bloquear esperando el procesamiento (que simula 2s).
    assert duracion < 1.0

    id_trabajo = datos["id_trabajo_notificacion"]
    r_estado = client.get(f"/recordatorios/trabajos/{id_trabajo}", headers=headers)
    assert r_estado.status_code == 200
    assert r_estado.json()["estado"] in ("pendiente", "procesando", "completado")

    # Se espera a que el worker termine y se confirma el estado final.
    time.sleep(2.5)
    r_estado_final = client.get(f"/recordatorios/trabajos/{id_trabajo}", headers=headers)
    assert r_estado_final.json()["estado"] == "completado"


# ---------- Autenticación optimizada ----------

def test_requests_repetidos_no_repiten_consulta_de_usuario():
    token = registrar_y_loguear("auth1@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    r1 = client.get("/tareas", headers=headers)  # primer request: MISS, sí consulta BD
    r2 = client.get("/tareas", headers=headers)  # segundo request: HIT de "usuario activo"

    consultas_1 = int(r1.headers["X-DB-Query-Count"])
    consultas_2 = int(r2.headers["X-DB-Query-Count"])
    # El segundo request no debe necesitar la consulta extra de verificación
    # de usuario que sí hizo el primero.
    assert consultas_2 < consultas_1
