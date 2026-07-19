from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Recordatorio, Usuario, RolUsuario
from ..schemas import RecordatorioCreate, RecordatorioOut, EstadoTrabajoOut
from ..dependencies import require_role
from ..worker import encolar_notificacion_recordatorio, consultar_estado_trabajo

router = APIRouter(prefix="/recordatorios", tags=["Recordatorios"])

permitido = require_role({RolUsuario.usuario_estandar, RolUsuario.administrador})


@router.post("", response_model=RecordatorioOut, status_code=status.HTTP_201_CREATED)
def crear_recordatorio(
    datos: RecordatorioCreate,
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(permitido),
):
    """Crea el recordatorio y ENCOLA de forma ASÍNCRONA el envío de su
    notificación (Semana 8, punto 4: tarea asíncrona mediante cola/worker).

    El endpoint responde de inmediato (no espera a que la notificación se
    arme/envíe, lo cual se simula con una demora de 2s en app/worker.py).
    El cliente puede consultar el avance con
    GET /recordatorios/trabajos/{id_trabajo}.
    """
    nuevo = Recordatorio(
        mensaje=datos.mensaje,
        fecha_hora=datos.fecha_hora,
        id_tarea=datos.id_tarea,
        id_usuario=usuario.id,
    )
    db.add(nuevo)
    db.commit()
    db.refresh(nuevo)

    id_trabajo = encolar_notificacion_recordatorio(nuevo.id, nuevo.mensaje)

    respuesta = RecordatorioOut.model_validate(nuevo)
    respuesta.id_trabajo_notificacion = id_trabajo
    return respuesta


@router.get("/trabajos/{id_trabajo}", response_model=EstadoTrabajoOut)
def estado_notificacion(
    id_trabajo: str,
    usuario: Usuario = Depends(permitido),
):
    """Consulta el estado del envío asíncrono de una notificación de
    recordatorio: pendiente -> procesando -> completado."""
    estado = consultar_estado_trabajo(id_trabajo)
    if estado is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trabajo no encontrado")
    return EstadoTrabajoOut(id_trabajo=id_trabajo, **estado)
