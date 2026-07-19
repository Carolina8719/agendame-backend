#!/bin/bash
set -e
cd /home/claude/agendame-backend
BASE=http://127.0.0.1:8001
OUT=/home/claude/agendame-backend/evidencias.txt
> "$OUT"

log() { echo -e "\n## $1" >> "$OUT"; }
extraer() { python3 -c "import json,sys;print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$1" "$2"; }

log "1. Registro de usuario estándar (público) - POST /auth/registro"
curl -s -X POST $BASE/auth/registro -H "Content-Type: application/json" \
  -d '{"correo":"maria@example.com","password":"Clave1234"}' -w "\nHTTP %{http_code}\n" >> "$OUT"

log "2. Registro de administrador (público) - POST /auth/registro"
curl -s -X POST $BASE/auth/registro -H "Content-Type: application/json" \
  -d '{"correo":"admin@example.com","password":"Clave1234","rol":"administrador"}' -w "\nHTTP %{http_code}\n" >> "$OUT"

log "3. Login con credenciales incorrectas - POST /auth/login"
curl -s -X POST $BASE/auth/login -H "Content-Type: application/json" \
  -d '{"correo":"maria@example.com","password":"Incorrecta1"}' -w "\nHTTP %{http_code}\n" >> "$OUT"

log "4. Login correcto (usuario estándar) - POST /auth/login"
curl -s -X POST $BASE/auth/login -H "Content-Type: application/json" \
  -d '{"correo":"maria@example.com","password":"Clave1234"}' -w "\nHTTP %{http_code}\n" > /tmp/resp.txt
cat /tmp/resp.txt >> "$OUT"
head -1 /tmp/resp.txt > /tmp/login_maria.json
ACCESS_MARIA=$(extraer /tmp/login_maria.json access_token)
REFRESH_MARIA=$(extraer /tmp/login_maria.json refresh_token)

log "5. Login correcto (administrador) - POST /auth/login"
curl -s -X POST $BASE/auth/login -H "Content-Type: application/json" \
  -d '{"correo":"admin@example.com","password":"Clave1234"}' -w "\nHTTP %{http_code}\n" > /tmp/resp.txt
cat /tmp/resp.txt >> "$OUT"
head -1 /tmp/resp.txt > /tmp/login_admin.json
ACCESS_ADMIN=$(extraer /tmp/login_admin.json access_token)

log "6. Acceso a ruta protegida SIN token - GET /tareas"
curl -s $BASE/tareas -w "\nHTTP %{http_code}\n" >> "$OUT"

log "7. Acceso a ruta protegida CON token inválido - GET /tareas"
curl -s $BASE/tareas -H "Authorization: Bearer token.invalido.xyz" -w "\nHTTP %{http_code}\n" >> "$OUT"

log "8. Crear tarea con token válido - POST /tareas"
curl -s -X POST $BASE/tareas -H "Authorization: Bearer $ACCESS_MARIA" -H "Content-Type: application/json" \
  -d '{"titulo":"Comprar ingredientes","descripcion":"Para la cena del sabado"}' -w "\nHTTP %{http_code}\n" > /tmp/resp.txt
cat /tmp/resp.txt >> "$OUT"
head -1 /tmp/resp.txt > /tmp/tarea.json
ID_TAREA=$(extraer /tmp/tarea.json id)

log "9. Listar tareas propias con token válido - GET /tareas"
curl -s $BASE/tareas -H "Authorization: Bearer $ACCESS_MARIA" -w "\nHTTP %{http_code}\n" >> "$OUT"

log "10. Acceso a endpoint de administrador con rol insuficiente - GET /admin/usuarios (usuario estándar)"
curl -s $BASE/admin/usuarios -H "Authorization: Bearer $ACCESS_MARIA" -w "\nHTTP %{http_code}\n" >> "$OUT"

log "11. Acceso a endpoint de administrador con rol correcto - GET /admin/usuarios (administrador)"
curl -s $BASE/admin/usuarios -H "Authorization: Bearer $ACCESS_ADMIN" -w "\nHTTP %{http_code}\n" >> "$OUT"

log "12. Renovación de token - POST /auth/refresh"
curl -s -X POST $BASE/auth/refresh -H "Content-Type: application/json" \
  -d "{\"refresh_token\":\"$REFRESH_MARIA\"}" -w "\nHTTP %{http_code}\n" >> "$OUT"

log "13. Acceso/edición de tarea de OTRO usuario (403 por propiedad del recurso) - PUT /tareas/{id}"
curl -s -X POST $BASE/auth/registro -H "Content-Type: application/json" -d '{"correo":"otro@example.com","password":"Clave1234"}' > /dev/null
curl -s -X POST $BASE/auth/login -H "Content-Type: application/json" -d '{"correo":"otro@example.com","password":"Clave1234"}' > /tmp/resp2.txt
ACCESS_OTRO=$(extraer /tmp/resp2.txt access_token)
curl -s -X PUT $BASE/tareas/$ID_TAREA -H "Authorization: Bearer $ACCESS_OTRO" -H "Content-Type: application/json" \
  -d '{"titulo":"intento no autorizado"}' -w "\nHTTP %{http_code}\n" >> "$OUT"

echo "listo"
