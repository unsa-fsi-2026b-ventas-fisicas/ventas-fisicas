# Ventas Físicas · Punto de venta

> **Entrega integrada:** el modo autónomo original sigue disponible. Para conectar con Almacén IPS, inicia Almacén primero y ejecuta `py iniciar.py --almacen` (Windows) o `python3 iniciar.py --almacen` (Linux/macOS). Revisa `INTEGRACION_POS_ALMACEN.md`. Los ejemplos de stock local de este README aplican al modo autónomo. En modo integrado, Almacén es la fuente de stock y se confirma la salida antes de pagar el ticket.


FSI 2026-B · UNSA · Tribu 2, Grupo B (Ingresos) · Equipo 3

Aplicación de caja para ventas presenciales. El cajero abre su turno, escanea artículos, recibe el pago y emite un ticket interno. La API de Django registra el detalle, los importes y el movimiento del inventario de demostración en una transacción. El frontend usa React, TypeScript, Vite y Tailwind CSS. Los importes están en soles y el día de operación se interpreta en la zona horaria de Lima.

## Inicio rápido con el ZIP

Descomprime el proyecto, abre una terminal en la carpeta `ventas-fisicas` y ejecuta lo siguiente. En CachyOS puedes usar tu shell fish habitual.

```fish
python iniciar.py
```

En Windows también puedes usar `py iniciar.py`. Necesitas Python 3.10 o posterior, con soporte para entornos virtuales y conexión a Internet en la primera instalación. El ZIP incluye la interfaz compilada. Desde una copia de Git, el mismo lanzador instala y compila el frontend si encuentra Node.js 22 y npm.

1. En el primer inicio, escribe una contraseña de al menos ocho caracteres para el usuario **cajero**. La terminal oculta los caracteres mientras escribes.
2. Abre **http://127.0.0.1:8000** e inicia sesión.
3. Ingresa el fondo inicial y pulsa **Abrir turno**. Puedes comenzar con S/ 100.00.
4. Para detener el servidor pulsa Ctrl+C. Al volver a ejecutar el comando se conservan las ventas, el stock y los turnos. Los datos locales están en `backend/caja.sqlite3`.

Si el puerto ya está ocupado, usa `python iniciar.py --puerto 8010`. Para cambiar tu contraseña después, ejecuta `.venv/bin/python backend/manage.py changepassword cajero` con la misma configuración de base de datos. En fish, para la base rápida, antepón `env DB_ENGINE=sqlite` al comando.

## Ejemplo de una venta en mostrador

| Paso | Acción del cajero | Resultado |
| --- | --- | --- |
| 1 | Presiona F2. Ingresa `ART001` y pulsa Enter dos veces, escribiendo el código en cada lectura. También puedes pulsar el artículo dos veces. | Dos teclados a S/ 45.00 cada uno. |
| 2 | Revisa el ticket. | Subtotal S/ 90.00, IGV académico de 18 % S/ 16.20 y total S/ 106.20. |
| 3 | Selecciona Efectivo, escribe 110 y pulsa Cobrar. | Ticket numerado, vuelto de S/ 3.80 y dos unidades menos en el inventario local de prueba. |
| 4 | Imprime el ticket o vuelve a abrirlo desde Historial. | El comprobante conserva los importes cobrados. |
| 5 | Abre Turnos y declara S/ 206.20 al cierre. | Con un fondo inicial de S/ 100.00 y esta única venta, la diferencia es S/ 0.00. |

El lector de barras debe funcionar como teclado y enviar Enter al final de cada lectura. El código interno de barras del teclado de muestra es `200000000001`. La caja también admite búsqueda por nombre, filtros por familia, cambio de cantidades y eliminación de artículos. El borrador se conserva al recargar la misma pestaña durante el turno.

**Tarjeta de demostración.** El cajero puede simular aprobación o rechazo. Un rechazo permite corregir el cobro y conserva el ticket en preparación. El sistema genera una referencia interna cuando la simulación se aprueba.

**Anulaciones.** Desde Historial, el cajero puede abrir un ticket pagado de su turno, indicar el motivo y confirmar la anulación. El historial conserva el ticket. Se restituyen las unidades y se ajusta el arqueo. Los turnos cerrados quedan disponibles para consulta.

**Entrega opcional.** La atención y el cobro ocurren en la tienda. Cuando el cliente solicita entrega, el cajero indica su nombre y dirección durante esa misma venta. La solicitud queda pendiente para Distribución.

## PostgreSQL

El proyecto admite PostgreSQL como base del módulo. Para levantar la base y la aplicación con Docker Compose, copia la plantilla a la raíz del proyecto, edita sus tres claves y ejecuta:

```bash
cp .env.example .env
docker compose up --build
```

Abre **http://127.0.0.1:8000**. El usuario inicial es `cajero` y la contraseña corresponde a `CAJA_PASSWORD`. Compose guarda la base en un volumen. Para detener los servicios conservando los datos, usa `docker compose down`.

Si ya tienes PostgreSQL, crea una base para el proyecto y define `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` y `DB_PORT` en la terminal. Ejecuta `python iniciar.py --postgres`. El backend usa las migraciones incluidas.

## Integración con el ERP

La caja incluye un catálogo y existencias persistentes de demostración por empresa. La consulta y la salida de stock local, el cobro y el registro de eventos se prueban sin depender de otros equipos. Los eventos quedan disponibles para Almacén, el registro compartido de Ingresos y Distribución. Cada consumidor recibe solo los eventos de su empresa y destino.

La reserva global entre canales requiere conectar el servicio autorizado de Almacén y acordar su contrato. La entrega del evento confirma su recepción por el consumidor. Los estados de reparto dependen de Distribución. Los tickets son internos, el pago con tarjeta es simulado y la solución académica no emite comprobantes electrónicos de SUNAT.

## Desarrollo y verificación

- [Backend y pruebas](backend/README.md)
- [Frontend y atajos de caja](frontend/README.md)
- [API y contrato de eventos ofrecido por Ventas Físicas](docs/INTEGRACION_TRIBU_INGRESOS.md)
- [Análisis y propuestas de diseño del equipo](docs/patrones-objetos/01_analisis.md)

El ZIP incluye el código fuente, las migraciones, las pruebas, la configuración de PostgreSQL y la interfaz compilada. Se parte del avance `168dec3` del [repositorio del equipo](https://github.com/unsa-fsi-2026b-ventas-fisicas/ventas-fisicas).
