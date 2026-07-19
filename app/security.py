"""
Funciones de seguridad centrales:
- Hashing de contraseñas con bcrypt (nunca se almacena texto plano).
- Creación y verificación de tokens JWT (acceso y actualización).

El payload del JWT incluye únicamente lo necesario, según recomienda
la guía: id de usuario, rol, tipo de token, iat y exp.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import jwt, JWTError
from passlib.context import CryptContext

from .config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verificar_password(password_plano: str, password_hash: str) -> bool:
    return pwd_context.verify(password_plano, password_hash)


def _crear_token(data: dict, expires_delta: timedelta, token_type: str) -> str:
    to_encode = data.copy()
    ahora = datetime.now(timezone.utc)
    to_encode.update({
        "iat": ahora,
        "exp": ahora + expires_delta,
        "type": token_type,
    })
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def crear_access_token(id_usuario: int, correo: str, rol: str) -> str:
    data = {"sub": str(id_usuario), "correo": correo, "rol": rol}
    return _crear_token(
        data,
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        "access",
    )


def crear_refresh_token(id_usuario: int) -> str:
    data = {"sub": str(id_usuario)}
    return _crear_token(
        data,
        timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        "refresh",
    )


def decodificar_token(token: str) -> Optional[dict]:
    """Devuelve el payload si el token es válido, o None si es inválido/expirado.

    jose lanza JWTError tanto para firma inválida como para expiración,
    por lo que ambos casos se tratan como 401 en las dependencias.
    """
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        return None
