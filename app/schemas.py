from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from .models import RolUsuario


# ---------- Auth ----------

class RegistroRequest(BaseModel):
    correo: EmailStr
    password: str = Field(min_length=8, max_length=72)
    rol: Optional[RolUsuario] = RolUsuario.usuario_estandar

    @field_validator("password")
    @classmethod
    def password_segura(cls, v: str) -> str:
        if not any(c.isdigit() for c in v):
            raise ValueError("La contraseña debe incluir al menos un número")
        if not any(c.isalpha() for c in v):
            raise ValueError("La contraseña debe incluir al menos una letra")
        return v


class LoginRequest(BaseModel):
    correo: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UsuarioOut(BaseModel):
    id: int
    correo: EmailStr
    rol: RolUsuario
    activo: bool

    model_config = {"from_attributes": True}


# ---------- Categorías ----------

class CategoriaCreate(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)


class CategoriaOut(BaseModel):
    id: int
    nombre: str

    model_config = {"from_attributes": True}


# ---------- Tareas ----------

class TareaCreate(BaseModel):
    titulo: str = Field(min_length=1, max_length=150)
    descripcion: Optional[str] = Field(default=None, max_length=1000)
    fecha_limite: Optional[datetime] = None
    id_categoria: Optional[int] = None


class TareaUpdate(BaseModel):
    titulo: Optional[str] = Field(default=None, min_length=1, max_length=150)
    descripcion: Optional[str] = Field(default=None, max_length=1000)
    completada: Optional[bool] = None
    fecha_limite: Optional[datetime] = None
    id_categoria: Optional[int] = None


class TareaOut(BaseModel):
    id: int
    titulo: str
    descripcion: Optional[str]
    completada: bool
    fecha_limite: Optional[datetime]
    id_categoria: Optional[int]

    model_config = {"from_attributes": True}


class TareaDetalleOut(BaseModel):
    """Igual que TareaOut, pero incluye el nombre de la categoría embebido.
    Se usa para demostrar el problema N+1 y su corrección (Semana 8)."""
    id: int
    titulo: str
    completada: bool
    id_categoria: Optional[int]
    categoria_nombre: Optional[str]

    model_config = {"from_attributes": True}


# ---------- Recordatorios ----------

class RecordatorioCreate(BaseModel):
    mensaje: str = Field(min_length=1, max_length=200)
    fecha_hora: datetime
    id_tarea: Optional[int] = None


class RecordatorioOut(BaseModel):
    id: int
    mensaje: str
    fecha_hora: datetime
    id_tarea: Optional[int]
    id_trabajo_notificacion: Optional[str] = None

    model_config = {"from_attributes": True}


class EstadoTrabajoOut(BaseModel):
    id_trabajo: str
    estado: str
    id_recordatorio: int
    creado_en: str
    completado_en: Optional[str] = None


# ---------- Errores estandarizados ----------

class ErrorResponse(BaseModel):
    detalle: str
