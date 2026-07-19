from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Usuario, RolUsuario
from ..schemas import UsuarioOut
from ..dependencies import require_role, invalidar_cache_usuario

router = APIRouter(prefix="/admin", tags=["Administración"])

# Solo administradores pueden acceder a estas rutas.
solo_admin = require_role({RolUsuario.administrador})


@router.get("/usuarios", response_model=list[UsuarioOut])
def listar_usuarios(db: Session = Depends(get_db), _admin: Usuario = Depends(solo_admin)):
    """Acceso a todos los registros del sistema, solo para soporte técnico (administrador)."""
    return db.query(Usuario).all()


@router.patch("/usuarios/{id_usuario}/desactivar", response_model=UsuarioOut)
def desactivar_usuario(
    id_usuario: int,
    db: Session = Depends(get_db),
    _admin: Usuario = Depends(solo_admin),
):
    usuario = db.query(Usuario).filter(Usuario.id == id_usuario).first()
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")
    usuario.activo = False
    db.commit()
    db.refresh(usuario)

    # Invalidación explícita: si no se hiciera esto, el usuario desactivado
    # podría seguir usando su access token hasta por 30s más (TTL de la caché
    # de "usuario activo" usada en get_current_user).
    invalidar_cache_usuario(usuario.id)
    return usuario
