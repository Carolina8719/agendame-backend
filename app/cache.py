"""
Caché cache-aside en memoria, con tiempo de vida (TTL) e invalidación explícita.

Patrón cache-aside:
1. Antes de consultar la base de datos, se revisa si el valor ya está en caché
   (cache_get). Si hay un HIT vigente, se devuelve directamente y se evita
   la consulta a la base de datos.
2. Si hay un MISS (no está o expiró), se consulta la base de datos, se
   guarda el resultado con cache_set(clave, valor, ttl), y se devuelve.
3. Cuando el dato cambia (crear/editar/eliminar), se invalida explícitamente
   la clave con cache_delete o cache_delete_prefix, para no servir datos
   obsoletos ("stale").

Se usa un caché en memoria (cachetools.TTLCache) por simplicidad y porque el
backend corre en un solo proceso. En producción, con varias instancias del
backend, se recomendaría un caché compartido (p. ej. Redis) manteniendo esta
misma interfaz (get/set/delete) para no tener que tocar la lógica de negocio.
"""
from threading import Lock
from cachetools import TTLCache

_lock = Lock()

# Un TTLCache por cada valor distinto de "ttl" usado en la app (60s, 30s, etc.)
_caches_por_ttl: dict[int, TTLCache] = {}

# Contadores para poder mostrar evidencia de hits/misses en las pruebas.
stats = {"hits": 0, "misses": 0}


def _cache_para_ttl(ttl: int) -> TTLCache:
    if ttl not in _caches_por_ttl:
        _caches_por_ttl[ttl] = TTLCache(maxsize=2048, ttl=ttl)
    return _caches_por_ttl[ttl]


def cache_get(key: str):
    """Devuelve el valor en caché si existe y sigue vigente, o None (MISS)."""
    with _lock:
        for cache in _caches_por_ttl.values():
            if key in cache:
                stats["hits"] += 1
                return cache[key]
        stats["misses"] += 1
        return None


def cache_set(key: str, value, ttl: int = 60) -> None:
    with _lock:
        _cache_para_ttl(ttl)[key] = value


def cache_delete(key: str) -> None:
    """Invalidación explícita de una clave puntual (p. ej. tras un POST/PATCH)."""
    with _lock:
        for cache in _caches_por_ttl.values():
            cache.pop(key, None)


def cache_delete_prefix(prefix: str) -> None:
    """Invalida todas las claves que comiencen con un prefijo (p. ej. por usuario)."""
    with _lock:
        for cache in _caches_por_ttl.values():
            for k in [k for k in list(cache.keys()) if k.startswith(prefix)]:
                cache.pop(k, None)


def reset_stats() -> None:
    stats["hits"] = 0
    stats["misses"] = 0
