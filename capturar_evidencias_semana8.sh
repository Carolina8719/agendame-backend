#!/bin/bash
# Script de evidencia para el taller de la Semana 8: compara el
# comportamiento ANTES (N+1, sin caché) y DESPUÉS (eager loading + caché)
# de la optimización, usando los encabezados X-DB-Query-Count y
# X-Response-Time-Ms que agrega el middleware de app/main.py.
set -e
cd /home/claude/agendame-backend
BASE=http://127.0.0.1:8002
OUT=/home/claude/agendame-backend/evidencias_semana8.txt
> "$OUT"

log() { echo -e "\n## $1" >> "$OUT"; }
extraer() { python3 -c "import json,sys;print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$1" "$2"; }

CORREO="benchmark_$RANDOM@example.com"

log "0. Registro y login del usuario de prueba"
curl -s -X POST $BASE/auth/registro -H "Content-Type: application/json" \
  -d "{\"correo\":\"$CORREO\",\"password\":\"Clave1234\"}" -w "\nHTTP %{http_code}\n" >> "$OUT"
curl -s -X POST $BASE/auth/login -H "Content-Type: application/json" \
  -d "{\"correo\":\"$CORREO\",\"password\":\"Clave1234\"}" -w "\nHTTP %{http_code}\n" > /tmp/resp.txt
cat /tmp/resp.txt >> "$OUT"
head -1 /tmp/resp.txt > /tmp/login.json
ACCESS=$(extraer /tmp/login.json access_token)
AUTH="Authorization: Bearer $ACCESS"

log "1. Preparar datos: 8 categorías distintas + 8 tareas (una por categoría)"
for i in $(seq 1 8); do
  CAT=$(curl -s -X POST $BASE/categorias -H "$AUTH" -H "Content-Type: application/json" \
    -d "{\"nombre\":\"Categoria $i\"}")
  ID_CAT=$(python3 -c "import json,sys;print(json.load(sys.stdin)['id'])" <<< "$CAT")
  curl -s -X POST $BASE/tareas -H "$AUTH" -H "Content-Type: application/json" \
    -d "{\"titulo\":\"Tarea $i\",\"id_categoria\":$ID_CAT}" > /dev/null
done
echo "Datos creados: 8 categorías, 8 tareas (evidencia en consola, no se detalla en el archivo)" >> "$OUT"

log "2. ANTES: GET /tareas/detalle?modo=lento  (problema N+1: 1 + N consultas)"
curl -s -D - -o /tmp/body_lento.json "$BASE/tareas/detalle?modo=lento" -H "$AUTH" | grep -iE "X-DB-Query-Count|X-Response-Time-Ms|HTTP" >> "$OUT"

log "3. DESPUÉS: GET /tareas/detalle?modo=optimizado  (eager loading: 2 consultas fijas)"
curl -s -D - -o /tmp/body_optimo.json "$BASE/tareas/detalle?modo=optimizado" -H "$AUTH" | grep -iE "X-DB-Query-Count|X-Response-Time-Ms|HTTP" >> "$OUT"

log "4. Verificación: ambos modos devuelven el mismo contenido"
diff /tmp/body_lento.json /tmp/body_optimo.json > /tmp/diff.txt && echo "Sin diferencias en el contenido (los datos son idénticos)" >> "$OUT" || cat /tmp/diff.txt >> "$OUT"

log "5. Caché cache-aside en /categorias: primera llamada (MISS, consulta la BD)"
curl -s -D - -o /tmp/cat1.json "$BASE/categorias" -H "$AUTH" | grep -iE "X-DB-Query-Count|X-Response-Time-Ms|HTTP" >> "$OUT"

log "6. Caché cache-aside en /categorias: segunda llamada (HIT, sin consultar la BD)"
curl -s -D - -o /tmp/cat2.json "$BASE/categorias" -H "$AUTH" | grep -iE "X-DB-Query-Count|X-Response-Time-Ms|HTTP" >> "$OUT"

log "7. Crear una categoría nueva invalida la caché"
curl -s -X POST $BASE/categorias -H "$AUTH" -H "Content-Type: application/json" -d '{"nombre":"Nueva"}' -w "\nHTTP %{http_code}\n" >> "$OUT"

log "8. Tras crear, la siguiente lectura vuelve a ser MISS (dato fresco, ya con 9 categorías)"
curl -s -D - -o /tmp/cat3.json "$BASE/categorias" -H "$AUTH" | grep -iE "X-DB-Query-Count|X-Response-Time-Ms|HTTP" >> "$OUT"
echo "Cantidad de categorías tras la invalidación: $(python3 -c "import json;print(len(json.load(open('/tmp/cat3.json'))))")" >> "$OUT"

log "9. Tarea asíncrona: crear un recordatorio responde de inmediato (no espera el envío)"
INICIO=$(date +%s.%N)
curl -s -X POST $BASE/recordatorios -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"mensaje":"Tomar agua","fecha_hora":"2026-08-01T09:00:00"}' > /tmp/recordatorio.json
FIN=$(date +%s.%N)
echo "Respuesta HTTP del POST /recordatorios:" >> "$OUT"
cat /tmp/recordatorio.json >> "$OUT"
echo "" >> "$OUT"
echo "Tiempo de respuesta del endpoint: $(python3 -c "print(f'{$FIN - $INICIO:.3f} s')")  (la notificación real tarda ~2s en procesarse en segundo plano)" >> "$OUT"
ID_TRABAJO=$(extraer /tmp/recordatorio.json id_trabajo_notificacion)

log "10. Estado del trabajo justo después de crearlo (probablemente 'pendiente' o 'procesando')"
curl -s $BASE/recordatorios/trabajos/$ID_TRABAJO -H "$AUTH" -w "\nHTTP %{http_code}\n" >> "$OUT"

sleep 2.5
log "11. Estado del trabajo tras esperar ~2.5s (debe estar 'completado')"
curl -s $BASE/recordatorios/trabajos/$ID_TRABAJO -H "$AUTH" -w "\nHTTP %{http_code}\n" >> "$OUT"

log "12. Autenticación optimizada: 3 requests seguidos a /tareas, mostrando X-DB-Query-Count"
for i in 1 2 3; do
  echo "--- request $i ---" >> "$OUT"
  curl -s -D - -o /dev/null "$BASE/tareas" -H "$AUTH" | grep -iE "X-DB-Query-Count|HTTP" >> "$OUT"
done

echo "listo"
