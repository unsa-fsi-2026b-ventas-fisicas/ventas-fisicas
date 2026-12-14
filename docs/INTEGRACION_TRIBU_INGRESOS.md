# API de Ventas Físicas e integración

## API del cajero

Las operaciones usan sesión de Django. Primero consulta `GET /api/sesion/` para recibir la cookie CSRF. Envía el valor de esa cookie en `X-CSRFToken` junto con la cookie de sesión en las escrituras. React lo hace automáticamente. La empresa se obtiene del perfil del cajero en el servidor.

| Método | Ruta | Función |
| --- | --- | --- |
| GET | `/api/sesion/` | Usuario, empresa y caja. |
| POST | `/api/sesion/entrar/` o `/api/sesion/salir/` | Iniciar con usuario y clave, o cerrar sesión. |
| GET | `/api/articulos/` | Catálogo con código interno, barras, precio sin IGV y stock de muestra. |
| GET | `/api/stock/ART001/` | Disponibilidad en formato ArtCod, ArtDes y StkCanDis. |
| GET / POST | `/api/turnos/` | Turno activo y últimos diez cierres, o apertura indicando fondo. |
| POST | `/api/turnos/cerrar/` | Cierre indicando turno y efectivo contado. |
| GET | `/api/ventas/?fecha=2026-12-09&pagina=1` | Historial de la empresa, 30 tickets por página. Sin fecha incluye todos los días. |
| POST | `/api/ventas/` | Cobro presencial con referencia única. |
| GET | `/api/ventas/1/` | Detalle e importes del ticket. |
| POST | `/api/ventas/1/anular/` | Anulación con motivo en el turno propio abierto. |
| GET | `/api/despachos/pendientes/` | Solicitudes locales de tickets pagados con entrega. |

Ejemplo de cobro con un turno abierto:

```json
{
  "turno": 1,
  "clave": "20133244-d813-4ebc-bea8-c9483c26022a",
  "cliente": "Cliente de mostrador",
  "items": [{"articulo_codigo": "ART001", "cantidad": 2}],
  "medio": "EFECTIVO",
  "recibido": "110.00",
  "total_esperado": "106.20"
}
```

La primera respuesta es 201 y el reintento equivalente devuelve 200. Un intento rechazado no compromete unidades. Para tarjeta simulada usa `TARJETA`, el total exacto como recibido y `tarjeta_aprobada`. Para entrega se requieren `solicitar_despacho: true`, un cliente y una dirección. Opcionalmente se guarda una referencia externa del cliente.

## Eventos disponibles para otros equipos

Este contrato pertenece a la API de Ventas Físicas. Ofrece eventos para que los equipos conecten sus consumidores. En esta entrega el inventario ejecutable es de demostración. La reserva global debe resolverse con el servicio real de Almacén antes de utilizar el flujo con ventas simultáneas físicas y virtuales en el ERP compartido.

| Destino | Al registrar la venta | Al anularla |
| --- | --- | --- |
| ALMACEN | SALIDA_SOLICITADA con códigos y cantidades | REVERSION_SOLICITADA |
| INGRESOS | VENTA_PAGADA con canal presencial, montos y artículos | VENTA_ANULADA |
| DISTRIBUCION | DESPACHO_SOLICITADO con nombre, dirección y artículos, si se pidió entrega | DESPACHO_CANCELADO, si correspondía |

1. Un administrador ejecuta `python manage.py acceso_erp --empresa "Local principal" --destino ALMACEN` desde el backend con la base correspondiente. La credencial se muestra una vez. La opción `--rotar` reemplaza una credencial existente.
2. El consumidor consulta `GET /api/integracion/eventos/` con `Authorization: Bearer <credencial>`. Obtiene hasta 100 pendientes, en orden de creación, únicamente de su empresa y destino. Cada entrada incluye `evento_id`, `tipo` y `datos`, con versión, canal, empresa, fecha y número de ticket.
3. El consumidor aplica la operación una sola vez usando `evento_id` como clave. Después confirma su recepción con `POST /api/integracion/eventos/<evento_id>/acuse/` y la misma credencial. Repetir el acuse devuelve 204. Una desconexión antes del acuse vuelve a dejar el evento disponible con el mismo identificador.
4. El consumidor continúa leyendo hasta vaciar la bandeja. El acuse registra recepción. La confirmación de salida de almacén o de entrega real depende del sistema responsable.

La escritura de los eventos ocurre en la misma transacción que la operación de caja. Un fallo de un consumidor conserva sus pendientes. La cancelación genera nuevos eventos y conserva el original para que el receptor pueda aplicar el orden correcto. Las claves técnicas son independientes de la sesión del cajero.

## Actualización: conexión Almacén IPS

Con `ALMACEN_URL` configurada, el POS consulta stock de Almacén IPS y registra una intención de venta antes de confirmar la salida por API. El evento de Almacén se marca recibido al confirmar; no se debe reprocesar por el consumidor de eventos. Ingresos y Distribución conservan su contrato. Ver `../INTEGRACION_POS_ALMACEN.md`.
