"""
Pruebas del flujo de autenticación/autorización pedido por la guía:
registro, login, acceso a rutas protegidas, renovación de token,
token ausente, token vencido, rol insuficiente, credenciales incorrectas
y acceso a recursos de otro usuario.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app import security

client = TestClient(app)


def registrar(correo, password="Clave1234", rol="usuario_estandar"):
    return client.post("/auth/registro", json={"correo": correo, "password": password, "rol": rol})


def login(correo, password="Clave1234"):
    return client.post("/auth/login", json={"correo": correo, "password": password})


# ---------- Registro y login ----------

def test_registro_exitoso():
    r = registrar("ana@example.com")
    assert r.status_code == 201
    assert r.json()["correo"] == "ana@example.com"


def test_registro_correo_duplicado():
    registrar("bruno@example.com")
    r = registrar("bruno@example.com")
    assert r.status_code == 409


def test_registro_password_debil_rechazada():
    r = registrar("debil@example.com", password="soloLetras")
    assert r.status_code == 422


def test_login_correcto_entrega_tokens():
    registrar("carla@example.com")
    r = login("carla@example.com")
    assert r.status_code == 200
    data = r.json()
    assert "access_token" in data and "refresh_token" in data


def test_login_credenciales_incorrectas():
    registrar("dario@example.com")
    r = login("dario@example.com", password="ClaveIncorrecta1")
    assert r.status_code == 401


# ---------- Rutas protegidas ----------

def test_acceso_sin_token_da_401():
    r = client.get("/tareas")
    assert r.status_code == 401


def test_acceso_con_token_invalido_da_401():
    r = client.get("/tareas", headers={"Authorization": "Bearer token_invalido"})
    assert r.status_code == 401


def test_acceso_con_token_expirado_da_401():
    registrar("elena@example.com")
    # Se genera un token ya vencido manipulando directamente la función de creación
    import jose.jwt as jwt_lib
    from app.config import settings
    from datetime import datetime, timedelta, timezone

    payload = {
        "sub": "1",
        "correo": "elena@example.com",
        "rol": "usuario_estandar",
        "type": "access",
        "iat": datetime.now(timezone.utc) - timedelta(minutes=30),
        "exp": datetime.now(timezone.utc) - timedelta(minutes=15),
    }
    token_vencido = jwt_lib.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    r = client.get("/tareas", headers={"Authorization": f"Bearer {token_vencido}"})
    assert r.status_code == 401


def test_crear_y_listar_tarea_propia():
    registrar("fabian@example.com")
    tokens = login("fabian@example.com").json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    r = client.post("/tareas", json={"titulo": "Comprar pan"}, headers=headers)
    assert r.status_code == 201

    r = client.get("/tareas", headers=headers)
    assert r.status_code == 200
    assert len(r.json()) == 1


def test_no_puede_editar_tarea_de_otro_usuario():
    registrar("gina@example.com")
    registrar("hugo@example.com")
    tokens_gina = login("gina@example.com").json()
    tokens_hugo = login("hugo@example.com").json()
    headers_gina = {"Authorization": f"Bearer {tokens_gina['access_token']}"}
    headers_hugo = {"Authorization": f"Bearer {tokens_hugo['access_token']}"}

    tarea = client.post("/tareas", json={"titulo": "Tarea de Gina"}, headers=headers_gina).json()

    r = client.put(f"/tareas/{tarea['id']}", json={"titulo": "hackeado"}, headers=headers_hugo)
    assert r.status_code == 403


def test_rol_insuficiente_en_endpoint_admin_da_403():
    registrar("ivan@example.com")
    tokens = login("ivan@example.com").json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    r = client.get("/admin/usuarios", headers=headers)
    assert r.status_code == 403


def test_admin_puede_listar_usuarios():
    registrar("root@example.com", rol="administrador")
    tokens = login("root@example.com").json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    r = client.get("/admin/usuarios", headers=headers)
    assert r.status_code == 200


# ---------- Refresh token ----------

def test_refresh_token_entrega_nuevo_access_token():
    registrar("julia@example.com")
    tokens = login("julia@example.com").json()

    r = client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 200
    assert "access_token" in r.json()


def test_refresh_con_access_token_es_rechazado():
    """Un access token no debe servir como refresh token."""
    registrar("karla@example.com")
    tokens = login("karla@example.com").json()

    r = client.post("/auth/refresh", json={"refresh_token": tokens["access_token"]})
    assert r.status_code == 401
