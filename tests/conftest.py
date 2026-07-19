import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Se fija UNA sola vez, antes de que cualquier test importe app.main (que crea
# el engine de SQLAlchemy). Si cada archivo de test fijara su propia URL,
# solo la del primer import tendría efecto, y los archivos de test
# terminarían compitiendo por la misma base de datos con resultados
# inconsistentes (como pasaba antes: "attempt to write a readonly database").
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_backend.db")

import pytest


@pytest.fixture(scope="session", autouse=True)
def limpiar_bd_al_final_de_toda_la_sesion():
    yield
    if os.path.exists("test_backend.db"):
        os.remove("test_backend.db")
