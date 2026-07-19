"""
Configuración centralizada de la aplicación.

Todas las claves y secretos se leen desde variables de entorno (.env),
nunca se dejan escritas en el código fuente, tal como exige la guía
de la Semana 7 (protección de credenciales, uso de variables de entorno).
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    # Clave secreta para firmar los JWT (HS256). En producción debe ser
    # un valor largo y aleatorio, distinto en cada entorno (dev/prod).
    SECRET_KEY: str = os.getenv("SECRET_KEY", "CHANGE_ME_IN_ENV_FILE")

    ALGORITHM: str = "HS256"

    # Vigencia de tokens según lo definido en el documento de diseño (sección B)
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15"))
    REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))

    # Base de datos (SQLite para desarrollo; en producción usar variable de entorno
    # apuntando a Postgres/MySQL, por ejemplo DATABASE_URL=postgresql://...)
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./agendame.db")


settings = Settings()
