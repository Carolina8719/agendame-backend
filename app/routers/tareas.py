from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import Tarea, Categoria, Usuario, RolUsuario
from ..schemas import TareaCreate, TareaUpdate, TareaOut, TareaDetalleOut
from ..dependencies import require_role
from ..query_metrics import obtener_conteo

router = APIRouter(prefix="/tareas", tags=["Tareas"])

permitido = require_role({RolUsuario.usuario_estandar, RolUsuario.administrador})


def _obtener_tarea_propia_o_404(db: Session, id_tarea: int, usuario: Usuario) -> Tarea:
    """Obtiene la tarea verificando PROPIEDAD del recurso.

    - Si la tarea no existe -> 404.
    - Si existe pero pertenece a otro usuario (y quien pide no es admin) -> 403,
      evitando que un usuario_estandar edite/elimine tareas ajenas aunque
      esté correctamente autenticado.
    """
    tarea = db.query(Tarea).filter(Tarea.id == id_tarea).first()
    if tarea is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tarea no encontrada")

    es_propietario = tarea.id_usuario == usuario.id
    es_admin = usuario.rol == RolUsuario.administrador
    if not es_propietario and not es_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puede operar sobre tareas de otro usuario",
        )
    return tarea


@router.get("", response_model=list[TareaOut])
def listar_tareas(db: Session = Depends(get_db), usuario: Usuario = Depends(permitido)):
    return db.query(Tarea).filter(Tarea.id_usuario == usuario.id).all()


@router.post("", response_model=TareaOut, status_code=status.HTTP_201_CREATED)
def crear_tarea(
    datos: TareaCreate,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(permitido),
):
    nueva = Tarea(
        titulo=datos.titulo,
        descripcion=datos.descripcion,
        fecha_limite=datos.fecha_limite,
        id_categoria=datos.id_categoria,
        id_usuario=usuario.id,
    )
    db.add(nueva)
    db.commit()
    db.refresh(nueva)
    return nueva


@router.get("/detalle", response_model=list[TareaDetalleOut])
def listar_tareas_con_categoria(
    modo: Literal["optimizado", "lento"] = "optimizado",
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(permitido),
):
    """Lista las tareas propias incluyendo el NOMBRE de su categoría.

    Este endpoint existe para DIAGNOSTICAR y DEMOSTRAR el problema N+1
    (Semana 8, puntos 1 y 3):

    - modo="lento": reproduce el problema. Se listan las tareas con una sola
      query, pero luego, por cada tarea, se accede a `tarea.categoria.nombre`
      SIN haberla precargado -> SQLAlchemy dispara una consulta adicional por
      cada tarea (lazy loading fila por fila): 1 (tareas) + N (categorías).

    - modo="optimizado" (por defecto): usa EAGER LOADING explícito con
      `selectinload(Tarea.categoria)`, que trae todas las categorías
      necesarias en una segunda consulta AGRUPADA (no una por tarea):
      total 2 consultas sin importar cuántas tareas existan.

    El número real de consultas ejecutadas se puede ver en el encabezado
    de respuesta `X-DB-Query-Count` (agregado por el middleware en main.py),
    lo que permite comparar "antes" (lento) y "después" (optimizado) con
    Postman sin necesitar herramientas externas de profiling.
    """
    conteo_antes = obtener_conteo()

    if modo == "lento":
        tareas = db.query(Tarea).filter(Tarea.id_usuario == usuario.id).all()
        resultado = [
            TareaDetalleOut(
                id=t.id,
                titulo=t.titulo,
                completada=t.completada,
                id_categoria=t.id_categoria,
                # Acceso perezoso a la relación: dispara 1 query extra por tarea.
                categoria_nombre=t.categoria.nombre if t.categoria else None,
            )
            for t in tareas
        ]
    else:
        tareas = (
            db.query(Tarea)
            .options(selectinload(Tarea.categoria))  # EAGER LOADING explícito
            .filter(Tarea.id_usuario == usuario.id)
            .all()
        )
        resultado = [
            TareaDetalleOut(
                id=t.id,
                titulo=t.titulo,
                completada=t.completada,
                id_categoria=t.id_categoria,
                categoria_nombre=t.categoria.nombre if t.categoria else None,
            )
            for t in tareas
        ]

    # Se deja disponible para depuración/logs; el conteo real lo añade el middleware.
    _ = obtener_conteo() - conteo_antes
    return resultado


@router.put("/{id_tarea}", response_model=TareaOut)
def actualizar_tarea(
    id_tarea: int,
    datos: TareaUpdate,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(permitido),
):
    tarea = _obtener_tarea_propia_o_404(db, id_tarea, usuario)
    for campo, valor in datos.model_dump(exclude_unset=True).items():
        setattr(tarea, campo, valor)
    db.commit()
    db.refresh(tarea)
    return tarea


@router.delete("/{id_tarea}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_tarea(
    id_tarea: int,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(permitido),
):
    tarea = _obtener_tarea_propia_o_404(db, id_tarea, usuario)
    db.delete(tarea)
    db.commit()
    return None
