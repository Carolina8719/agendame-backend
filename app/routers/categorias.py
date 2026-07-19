from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Categoria, Usuario, RolUsuario
from ..schemas import CategoriaCreate, CategoriaOut
from ..dependencies import require_role
from ..cache import cache_get, cache_set, cache_delete

router = APIRouter(prefix="/categorias", tags=["Categorías"])

# Ambos roles pueden gestionar sus propias categorías.
permitido = require_role({RolUsuario.usuario_estandar, RolUsuario.administrador})

TTL_CATEGORIAS_SEGUNDOS = 60


def _clave_cache_categorias(id_usuario: int) -> str:
    return f"categorias:usuario:{id_usuario}"


@router.get("", response_model=list[CategoriaOut])
def listar_categorias(db: Session = Depends(get_db), usuario: Usuario = Depends(permitido)):
    """Endpoint PROTEGIDO: solo devuelve las categorías del usuario autenticado
    (propiedad del recurso), nunca las de otros usuarios.

    CACHÉ (cache-aside, Semana 8 punto 2): las categorías de un usuario
    cambian poco (se crean rara vez, no se editan aquí), por lo que es un
    buen candidato a caché. Se guarda por 60 segundos y se invalida de forma
    explícita en crear_categoria() apenas se crea una nueva, para no servir
    una lista desactualizada.
    """
    clave = _clave_cache_categorias(usuario.id)
    en_cache = cache_get(clave)
    if en_cache is not None:
        return en_cache  # HIT: se evita la consulta a la base de datos

    categorias = db.query(Categoria).filter(Categoria.id_usuario == usuario.id).all()
    resultado = [CategoriaOut.model_validate(c) for c in categorias]
    cache_set(clave, resultado, ttl=TTL_CATEGORIAS_SEGUNDOS)  # MISS: se guarda para la próxima
    return resultado


@router.post("", response_model=CategoriaOut, status_code=status.HTTP_201_CREATED)
def crear_categoria(
    datos: CategoriaCreate,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(permitido),
):
    nueva = Categoria(nombre=datos.nombre, id_usuario=usuario.id)
    db.add(nueva)
    db.commit()
    db.refresh(nueva)

    # Invalidación explícita: la lista cacheada para este usuario ya no es válida.
    cache_delete(_clave_cache_categorias(usuario.id))
    return nueva
