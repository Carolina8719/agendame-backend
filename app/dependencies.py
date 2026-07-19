"""
Dependencias reutilizables que actúan como middleware/guardia de rutas:

1. get_current_user: verifica que exista un token de acceso válido.
   - Sin token           -> 401
   - Token inválido/exp. -> 401
2. require_role: verifica, además, que el rol del usuario autenticado
   coincida con el/los rol(es) permitido(s) para el endpoint.
   - Rol insuficiente    -> 403

Esto respeta la distinción exigida por la guía entre 401 (no autenticado)
y 403 (autenticado pero sin permiso).
"""
from typing import Iterable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from .database import get_db
from .models import Usuario, RolUsuario
from .security import decodificar_token
from .cache import cache_get, cache_set, cache_delete

bearer_scheme = HTTPBearer(auto_error=False)

# TTL corto: acota cuánto puede tardar en notarse una desactivación de cuenta
# (trade-off explícito entre rendimiento y "revocación inmediata").
TTL_USUARIO_ACTIVO_SEGUNDOS = 30


def _clave_cache_usuario(id_usuario: int) -> str:
    return f"usuario_activo:{id_usuario}"


def invalidar_cache_usuario(id_usuario: int) -> None:
    """Se llama al desactivar/reactivar una cuenta, para no esperar el TTL."""
    cache_delete(_clave_cache_usuario(id_usuario))


def get_current_user(
    credenciales: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Usuario:
    """Valida el access token y confirma que el usuario siga activo.

    OPTIMIZACIÓN DE AUTENTICACIÓN (Semana 8, punto 6): el JWT ya trae
    id, correo y rol firmados, por lo que NO es necesario volver a
    consultarlos en la base de datos en cada request. Sin embargo, sí se
    necesita poder revocar el acceso si un administrador desactiva la
    cuenta, y eso no puede saberse solo con el token.

    Para no ejecutar una consulta SQL en CADA request protegido (lo cual
    sería una consulta redundante, ya que el estado "activo" de un usuario
    casi nunca cambia), se aplica caché cache-aside: el resultado de
    "¿este usuario está activo?" se guarda 30 segundos. Si un admin
    desactiva la cuenta, se invalida la clave de inmediato
    (invalidar_cache_usuario), sin esperar a que expire el TTL.
    """
    credenciales_invalidas = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No autenticado: token ausente, inválido o expirado",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credenciales is None:
        # Token ausente en la solicitud
        raise credenciales_invalidas

    payload = decodificar_token(credenciales.credentials)
    if payload is None or payload.get("type") != "access":
        # Token inválido, expirado, o es un refresh token usado como access token
        raise credenciales_invalidas

    id_usuario = int(payload.get("sub"))
    clave_cache = _clave_cache_usuario(id_usuario)
    activo_en_cache = cache_get(clave_cache)

    if activo_en_cache is False:
        # Ya sabemos (por caché) que está desactivado: ni siquiera se consulta la BD.
        raise credenciales_invalidas

    if activo_en_cache is None:
        # MISS: primera vez en este TTL, sí se consulta la base de datos.
        usuario_db = db.query(Usuario).filter(Usuario.id == id_usuario).first()
        if usuario_db is None:
            raise credenciales_invalidas
        cache_set(clave_cache, usuario_db.activo, ttl=TTL_USUARIO_ACTIVO_SEGUNDOS)
        if not usuario_db.activo:
            raise credenciales_invalidas
        return usuario_db

    # HIT y activo=True: reconstruir el usuario desde el propio JWT, sin
    # consultar la base de datos (evita la consulta redundante).
    usuario = Usuario(
        id=id_usuario,
        correo=payload.get("correo"),
        rol=RolUsuario(payload.get("rol")),
        activo=True,
    )
    return usuario


def require_role(roles_permitidos: Iterable[RolUsuario]):
    """Fábrica de dependencias: exige que el usuario autenticado tenga
    alguno de los roles indicados. Se usa después de get_current_user,
    por lo que la autenticación ya fue verificada (401) y aquí solo se
    valida la autorización (403).
    """
    roles_permitidos = set(roles_permitidos)

    def _verificar(usuario: Usuario = Depends(get_current_user)) -> Usuario:
        if usuario.rol not in roles_permitidos:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tiene permisos suficientes para esta operación",
            )
        return usuario

    return _verificar
