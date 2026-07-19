from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Usuario
from ..schemas import RegistroRequest, LoginRequest, RefreshRequest, TokenResponse, UsuarioOut
from ..security import hash_password, verificar_password, crear_access_token, crear_refresh_token, decodificar_token

router = APIRouter(prefix="/auth", tags=["Autenticación"])


@router.post("/registro", response_model=UsuarioOut, status_code=status.HTTP_201_CREATED)
def registro(datos: RegistroRequest, db: Session = Depends(get_db)):
    """Endpoint PÚBLICO: crea una nueva cuenta de usuario."""
    existente = db.query(Usuario).filter(Usuario.correo == datos.correo).first()
    if existente:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="El correo ya está registrado")

    nuevo_usuario = Usuario(
        correo=datos.correo,
        password_hash=hash_password(datos.password),
        rol=datos.rol,
    )
    db.add(nuevo_usuario)
    db.commit()
    db.refresh(nuevo_usuario)
    return nuevo_usuario


@router.post("/login", response_model=TokenResponse)
def login(datos: LoginRequest, db: Session = Depends(get_db)):
    """Endpoint PÚBLICO: valida credenciales y entrega access + refresh token."""
    usuario = db.query(Usuario).filter(Usuario.correo == datos.correo).first()

    credenciales_invalidas = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Correo o contraseña incorrectos",
    )

    if usuario is None or not verificar_password(datos.password, usuario.password_hash):
        raise credenciales_invalidas

    if not usuario.activo:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="La cuenta está desactivada")

    access = crear_access_token(usuario.id, usuario.correo, usuario.rol.value)
    refresh = crear_refresh_token(usuario.id)
    return TokenResponse(access_token=access, refresh_token=refresh)


@router.post("/refresh", response_model=TokenResponse)
def refrescar_token(datos: RefreshRequest, db: Session = Depends(get_db)):
    """Endpoint PÚBLICO (requiere refresh token válido, no credenciales):
    entrega un nuevo access token sin exigir usuario/contraseña de nuevo."""
    payload = decodificar_token(datos.refresh_token)
    if payload is None or payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token ausente, inválido o expirado",
        )

    usuario = db.query(Usuario).filter(Usuario.id == int(payload["sub"])).first()
    if usuario is None or not usuario.activo:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario no válido")

    nuevo_access = crear_access_token(usuario.id, usuario.correo, usuario.rol.value)
    nuevo_refresh = crear_refresh_token(usuario.id)  # rotación simple del refresh token
    return TokenResponse(access_token=nuevo_access, refresh_token=nuevo_refresh)
