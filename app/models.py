import enum
from datetime import datetime

from sqlalchemy import (
    Column, Integer, String, DateTime, Boolean, ForeignKey, Enum, Text
)
from sqlalchemy.orm import relationship

from .database import Base


class RolUsuario(str, enum.Enum):
    usuario_estandar = "usuario_estandar"
    administrador = "administrador"


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    correo = Column(String, unique=True, index=True, nullable=False)
    # Nunca se guarda la contraseña en texto plano: solo el hash (bcrypt).
    password_hash = Column(String, nullable=False)
    rol = Column(Enum(RolUsuario), default=RolUsuario.usuario_estandar, nullable=False)
    activo = Column(Boolean, default=True)
    creado_en = Column(DateTime, default=datetime.utcnow)

    # LAZY LOADING (por defecto, lazy="select"): las tareas/categorías/recordatorios
    # de un usuario NO se cargan automáticamente al leer el Usuario.
    # Justificación: el usuario se lee en CADA request para autenticar
    # (get_current_user). Si esta relación fuera "eager" (joinedload por
    # defecto), cada verificación de token traería también todas sus tareas,
    # aunque el 90% de los endpoints protegidos no las necesiten en ese
    # momento. Se prefiere lazy aquí y se activa eager loading puntualmente,
    # solo en las consultas que sí van a usar la relación (ver routers/tareas.py).
    tareas = relationship(
        "Tarea", back_populates="propietario", cascade="all, delete-orphan", lazy="select"
    )
    categorias = relationship("Categoria", back_populates="propietario", cascade="all, delete-orphan")
    recordatorios = relationship("Recordatorio", back_populates="propietario", cascade="all, delete-orphan")


class Categoria(Base):
    __tablename__ = "categorias"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False)
    id_usuario = Column(Integer, ForeignKey("usuarios.id"), nullable=False)

    propietario = relationship("Usuario", back_populates="categorias")
    tareas = relationship("Tarea", back_populates="categoria")


class Tarea(Base):
    __tablename__ = "tareas"

    id = Column(Integer, primary_key=True, index=True)
    titulo = Column(String, nullable=False)
    descripcion = Column(Text, nullable=True)
    completada = Column(Boolean, default=False)
    fecha_limite = Column(DateTime, nullable=True)

    id_usuario = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    id_categoria = Column(Integer, ForeignKey("categorias.id"), nullable=True)

    propietario = relationship("Usuario", back_populates="tareas")
    # La relación en sí queda en lazy="select" (perezosa) por defecto: se
    # activa EAGER LOADING de forma explícita solo en la consulta de
    # /tareas/detalle mediante selectinload(Tarea.categoria), que es donde
    # realmente se necesita el nombre de la categoría de cada tarea.
    categoria = relationship("Categoria", back_populates="tareas", lazy="select")


class Recordatorio(Base):
    __tablename__ = "recordatorios"

    id = Column(Integer, primary_key=True, index=True)
    mensaje = Column(String, nullable=False)
    fecha_hora = Column(DateTime, nullable=False)

    id_usuario = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    id_tarea = Column(Integer, ForeignKey("tareas.id"), nullable=True)

    propietario = relationship("Usuario", back_populates="recordatorios")
