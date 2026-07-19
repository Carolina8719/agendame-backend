$base = "http://127.0.0.1:8000"

$login = Invoke-RestMethod -Uri "$base/auth/login" -Method Post -ContentType "application/json" -Body '{"correo":"mc.vincesp@uea.edu.ec","password":"Melanie1987"}'
$token = $login.access_token
$headers = @{ Authorization = "Bearer $token" }

Invoke-RestMethod -Uri "$base/tareas" -Method Post -Headers $headers -ContentType "application/json" -Body '{"titulo":"Tarea Hogar","id_categoria":1}' -UseBasicParsing | Out-Null
Invoke-RestMethod -Uri "$base/tareas" -Method Post -Headers $headers -ContentType "application/json" -Body '{"titulo":"Tarea Trabajo","id_categoria":2}' -UseBasicParsing | Out-Null
Invoke-RestMethod -Uri "$base/tareas" -Method Post -Headers $headers -ContentType "application/json" -Body '{"titulo":"Tarea Salud","id_categoria":3}' -UseBasicParsing | Out-Null

Write-Host "=== MODO LENTO ==="
$r1 = Invoke-WebRequest -Uri "$base/tareas/detalle?modo=lento" -Headers $headers -UseBasicParsing
$r1.Headers["X-DB-Query-Count"]

Write-Host "=== MODO OPTIMIZADO ==="
$r2 = Invoke-WebRequest -Uri "$base/tareas/detalle?modo=optimizado" -Headers $headers -UseBasicParsing
$r2.Headers["X-DB-Query-Count"]