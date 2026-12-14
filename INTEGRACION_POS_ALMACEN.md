# Ventas Físicas + Almacén IPS — entrega integrada

## 1. Inicio recomendado: Windows + Docker Desktop

1. Instala Docker Desktop con WSL 2 y abre Docker Desktop. Necesitas internet la primera vez para descargar imágenes/dependencias. Para la prueba automática necesitas Python 3.10+ (comando `py` en Windows).
2. Descomprime el ZIP completo en una sola carpeta. No muevas las carpetas `ventas-fisicas` y `Proyecto-Almacen-IPS`: el `compose.yaml` raíz las usa como contexto de construcción.
3. Abre PowerShell dentro de la carpeta que contiene `compose.yaml` y ejecuta:

   ```powershell
   docker compose up -d --build
   docker compose ps
   ```

   La primera ejecución construye las imágenes, inicia dos PostgreSQL independientes, aplica migraciones y crea el catálogo sandbox. Para observar el arranque:

   ```powershell
   docker compose logs -f almacen-api ventas-api almacen-ui
   ```

   Ctrl+C sale del visor de logs, no detiene los servicios. El backend de almacén debe aparecer `healthy` y el POS también. No necesitas crear bases manualmente, ejecutar npm ni instalar Django en Windows para esta opción.

| Módulo | URL | Usuario | Contraseña demo |
|---|---|---|---|
| Ventas físicas / POS | http://127.0.0.1:8000 | `cajero` | `cajero12345` |
| Almacén / interfaz | http://127.0.0.1:5174 | `admin@demo.pe` | `admin12345` |
| API de almacén | http://127.0.0.1:8001/health/ | — | — |
| Swagger de almacén | http://127.0.0.1:8001/api/docs/ | — | — |

En Almacén elige **POS Sandbox** (RUC de prueba `20987654326`) si aparece el selector de empresa. El almacén de prueba es `ALM-POS` / Almacén POS. No es una empresa fiscal oficial. La URL de salud solo comprueba que el servicio está escuchando; la prueba automática comprueba el flujo real.

Las claves predeterminadas son **solo para demostración local**. Los puertos del paquete común están vinculados a loopback. Si deseas personalizarlas antes de arrancar, copia `.env.example` como `.env` en la raíz (`Copy-Item .env.example .env`) y edita el archivo. Cambiar las contraseñas de creación no modifica usuarios/bases ya existentes; usa las herramientas de administración para rotarlas. Nunca expongas esta configuración de demo en Internet.

## 2. Prueba automática de extremo a extremo

Ejecuta desde la raíz, con Docker ya iniciado y sin turno abierto en el POS:

```powershell
py probar_integracion.py
```

Linux/macOS: `python3 probar_integracion.py`.

El script usa solo la biblioteca estándar de Python. Inicia sesión, comprueba autenticación técnica, consulta existencias, abre turno con S/ 100, cobra dos teclados, comprueba el movimiento confirmado en Almacén, repite la misma solicitud, prueba stock insuficiente, anula la venta, comprueba reversión idempotente y cierra el turno. En una instalación limpia la secuencia es **10 → 8 → 10**. El script restaura stock y deja el ticket anulado y movimientos auditables, no borra el historial. Si falla, conserva los datos para diagnóstico y puede quedar un turno abierto; revisa el POS antes de reejecutar.

El texto de éxito esperado es `PRUEBA COMPLETA: integración venta/anulación verificada; stock restaurado.` No se trata de una salida capturada: se obtiene al ejecutar la prueba contra servicios funcionando.

## 3. Prueba manual, ideal para una exposición

1. En Almacén, abre **Stock**, elige Almacén POS, busca `ART001`. En una base nueva, Física = 10, Reservada = 0, Disponible = 10.
2. En Ventas inicia sesión con `cajero`, abre turno con fondo inicial S/ 100.00.
3. Busca `ART001` (Teclado), agrégalo dos veces. Precio unitario sin IGV S/ 45.00, subtotal S/ 90.00, IGV S/ 16.20, total S/ 106.20. Selecciona Efectivo, recibido S/ 110.00, pulsa Cobrar. Vuelto S/ 3.80.
4. Guarda el número `VF-...`. En Almacén recarga la página Stock (F5): ART001 debe mostrar 8 unidades. En Movimientos busca ese ticket o `POS académico`; debe existir SALIDA CONFIRMADA. En Kardex filtra ART001 y Almacén POS: el registro de salida es de 2 unidades.
5. En Ventas, abre Historial, elige ese ticket, indica el motivo de anulación y confirma. El turno debe seguir abierto.
6. Vuelve a Almacén y recarga: ART001 vuelve a 10. El movimiento original estará ANULADO y habrá una ENTRADA de reversión CONFIRMADA, conservando el kardex.
7. Cierra el turno declarando S/ 100.00 (si no hubo otras ventas), diferencia S/ 0.00.

| Acción | Stock ART001 | Estado POS | Registro Almacén |
|---|---:|---|---|
| Antes de vender | 10 | — | Saldo inicial |
| Cobrar 2 | 8 | PAGADA | SALIDA CONFIRMADA |
| Repetir misma clave | 8 | Mismo ticket | Sin duplicar |
| Anular | 10 | ANULADA | ENTRADA reversa CONFIRMADA |

Si corriste otras ventas, compara con la cantidad inicial real en lugar de asumir 10.

## 4. Prueba de caída y recuperación

Con turno abierto y catálogo cargado, prepara una venta pero antes de cobrar ejecuta en otra terminal:

```powershell
docker compose stop almacen-api
```

Al cobrar debe mostrarse error de disponibilidad/resultado indeterminado (HTTP 503); no se emite ticket pagado antes de que Almacén confirme. Una intención de cobro puede quedar PENDIENTE en la base del POS. No abras otro cobro ni cierres el turno hasta recuperar la operación. Vuelve a iniciar:

```powershell
docker compose start almacen-api
docker compose ps
```

Cuando esté `healthy`, reintenta el mismo cobro en la misma pestaña. El frontend conserva la clave UUID; Almacén reconoce la misma solicitud. Si se perdió la pestaña, puedes recuperar las operaciones registradas:

```powershell
docker compose exec ventas-api python manage.py recuperar_almacen
```

Consulta el historial para localizar el ticket recuperado. Si la interrupción fue durante la anulación, repite la anulación o usa el mismo comando. Si aparece una inconsistencia persistente, revisa `docker compose logs almacen-api ventas-api`; no borres volúmenes para resolverla. La confirmación de efectivo/tarjeta sigue siendo académica; no integra una pasarela real.

## 5. Arquitectura y contrato

```
POS React :8000 -> Django Ventas :8000 -> PostgreSQL ventas
                         |
                         | HTTP JSON / token de servicio
                         v
Almacén React :5174 -> Django Almacén :8001 -> PostgreSQL almacén
                                             Stock / Movimientos / Kardex
```

- Ventas mantiene los precios de mostrador y el catálogo original (ART001–ART012). El stock disponible lo consulta en Almacén, usando SKU = código del POS; en modo integrado no descuenta el stock simulado local.
- Almacén registra y confirma salidas con su `MovimientoService` existente; su motor aplica cantidades y kardex en transacción. La reversión usa la anulación del movimiento original, no una edición directa del saldo. El seed crea productos compatibles, con cantidades originales del POS y costos demostrativos equivalentes a la mitad del precio redondeado a dos decimales; no son costos contables reales.
- El POS registra primero una intención persistente `PENDIENTE`, después solicita la salida, finalmente cambia a `PAGADA` y emite sus eventos. Un rechazo de stock confirmado elimina solo la intención provisional; un fallo indeterminado conserva la intención para reintentar. No se confirma ni cierra el turno si queda una operación pendiente. En una anulación, la intención de reversión también se conserva hasta confirmar.
- `external_id = POS:<UUID del cobro>` identifica una salida. Las repeticiones con los mismos datos devuelven el movimiento existente. La anulación es idempotente mediante el movimiento reverso original. La entrega conserva eventos de Ingresos y Distribución; los eventos de Almacén ya aplicados se registran con acuse para que otro consumidor no descuente de nuevo. Los otros equipos no están conectados en este paquete.
- Se usa una empresa sandbox separada (`es_oficial=False`), no la empresa fiscal del demo original. Como el ticket es interno y no un comprobante fiscal, la salida se registra con tipo de operación `99` (Otros), tipo de comprobante `00`; es una decisión académica, no una clasificación fiscal para producción. El POS vende unidades enteras sin selección de ubicación/lote/serie; solo consume saldos sin ubicación/lote de productos compatibles NIU con promedio/FIFO. No sincroniza precios, altas de SKU ni inventario de otras empresas automáticamente.
- Las bases son independientes: no existe una transacción ACID distribuida entre ellas. La intención persistida y la idempotencia permiten recuperación de fallos comunes; discrepancias causadas por edición manual o pérdida/restauración independiente de una base requieren conciliación. No usar con datos reales sin un contrato ERP acordado, autenticación/HTTPS, reconciliación operativa, prueba de concurrencia en PostgreSQL y procedimientos de pagos/fiscalidad.

Endpoints nuevos, bajo `/api/v1/integraciones/pos/` en Almacén:

| Método | Ruta | Uso |
|---|---|---|
| GET | `stock/` | SKU y cantidad entera disponible |
| POST | `salida/` | Confirmar salida idempotente |
| POST | `reversion/` | Anular la salida original y restituir stock |

Headers: `Authorization: Bearer <POS_TOKEN>` y `X-POS-Empresa: Local principal`. El token queda en servidores, no en el navegador. Ejemplo de consulta en PowerShell (claves predeterminadas):

```powershell
$h = @{ Authorization = 'Bearer pos-local-demo-2026-cambiar-para-produccion'; 'X-POS-Empresa' = 'Local principal' }
Invoke-RestMethod -Uri 'http://127.0.0.1:8001/api/v1/integraciones/pos/stock/' -Headers $h | ConvertTo-Json -Depth 5
```

El cuerpo de salida/reversión es `{"clave":"<UUID>","ticket":"VF-000001","articulos":[{"codigo":"ART001","cantidad":2}]}`. No dispares una salida manual sobre un ticket inexistente del POS: cambiaría existencias sin una venta local. Usa el script para probar el ciclo completo.

## 6. Arrancar proyectos separados (alternativa)

Si descargaste los dos ZIP individuales, primero abre PowerShell en `Proyecto-Almacen-IPS`:

```powershell
docker compose up -d --build
```

Luego, en otra terminal dentro de `ventas-fisicas`, con Python instalado:

```powershell
py iniciar.py --almacen
```

En el primer arranque se te pide una contraseña nueva para `cajero` (mínimo 8 caracteres), no necesariamente la del Docker común. Almacén tiene las mismas credenciales demo. El flag `--almacen` activa la integración con `127.0.0.1:8001`; si lo omites, POS vuelve a su modo original de demostración local. Mantén el mismo modo para los cobros del turno. Si configuraste un token distinto, exporta `$env:ALMACEN_TOKEN = 'tu-token'` antes de iniciar POS y usa el mismo `POS_TOKEN` al iniciar Almacén. Para una configuración con dos Docker Compose independientes, en `.env` de Ventas (copia su plantilla raíz y completa claves) define `ALMACEN_URL=http://host.docker.internal:8001`, `ALMACEN_TOKEN` y `ALMACEN_EMPRESA=Local principal` y ejecuta `docker compose up -d --build`. No uses el paquete común a la vez que las instancias separadas (colisión de puertos).

## 7. Comandos útiles / verificación

```powershell
docker compose ps
docker compose logs --tail 100 almacen-api ventas-api almacen-ui
docker compose exec ventas-api python manage.py check
docker compose exec almacen-api python manage.py check
```

Pruebas Django de integración (usan bases de test independientes; PostgreSQL necesita permiso CREATEDB, incluido en los usuarios iniciales del Compose):

```powershell
docker compose exec ventas-api sh -c 'ALMACEN_URL= python manage.py test ventas --noinput'
docker compose exec almacen-api python manage.py test apps.integraciones --noinput
```

Los tests POS deshabilitan la URL por defecto para preservar las pruebas autónomas existentes; `test_almacen.py` activa el modo integrado con mocks. Almacén prueba el ciclo, autorización y rechazo multilínea. La prueba `probar_integracion.py` es la que une ambas bases reales.

Para detener sin borrar datos: `docker compose down`. Para arrancar otra vez: `docker compose up -d`. **Solo si deseas eliminar totalmente las bases de prueba**, `docker compose down -v` (destructivo: borra ventas, turnos, movimientos e inventario del paquete común).

## 8. Estado de verificación de esta entrega

Se inspeccionaron los ZIP originales y se modificaron ambos backends, configuración y scripts. Se validó sintaxis de Python, YAML, script de entrada de Linux y JavaScript compilado. No se pudo ejecutar Django, Docker, PostgreSQL ni las pruebas de integración completas en el entorno de entrega: no tiene Docker/Django y la instalación por red falló por resolución DNS. Por ello el resultado de las pruebas de extremo a extremo es **pendiente de ejecutar en tu PC**, no una certificación de ejecución. El archivo `probar_integracion.py` y las pruebas Django se entregan para realizar esa validación. No se modificaron repositorios remotos ni bases de datos originales.
