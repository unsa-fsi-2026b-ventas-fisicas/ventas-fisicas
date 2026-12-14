# Frontend de caja

Equipo 3 · Tribu 2 · Responsable de frontend del equipo: Fabricio Gabriel Jimenez Paredes.

React, Vite, TypeScript y Tailwind CSS. La aplicación está dirigida al cajero de un establecimiento. El pago se registra en soles y el ticket se puede imprimir o guardar como PDF desde el diálogo de impresión del navegador.

## Pantallas

- **Caja.** Búsqueda por código, nombre o código de barras, filtros por familia y ticket con controles de cantidad. F2 enfoca el lector. Enter agrega la coincidencia. El operador registra efectivo o el resultado de una tarjeta simulada.
- **Historial.** Tickets por fecha de Lima, artículos, importes, impresión y anulación con motivo durante el turno propio.
- **Turnos.** Apertura con fondo inicial, ventas en efectivo y con tarjeta, efectivo esperado, efectivo contado y diferencia de cierre.

Los artículos y los tickets se consultan en Django. Se muestran los errores que devuelve el servidor. Ante una interrupción durante el cobro, la opción de reintento utiliza la misma referencia. El servidor decide el importe final y la disponibilidad.

## Desarrollo

Arranca el backend en `127.0.0.1:8000`. Desde `frontend/`, con Node.js 22 y npm:

```bash
npm ci
npm run dev
```

Abre el puerto indicado por Vite, normalmente **http://127.0.0.1:5173**. El proxy envía `/api/` a Django. Para compilar la interfaz ejecuta `npm run build`. WhiteNoise sirve las fuentes y los recursos compilados al iniciar Django. Si modificas el código del ZIP y arrancas con `iniciar.py`, vuelve a compilar para que se vean tus cambios.

## Prueba de navegador

Con el frontend compilado, desde la raíz del proyecto y usando el entorno creado por el lanzador:

```bash
.venv/bin/python -m pip install playwright
.venv/bin/python -m playwright install chromium
.venv/bin/python pruebas/navegador.py
```

La prueba abre una base SQLite temporal, crea un cajero de prueba, escanea un artículo, recarga el borrador y simula la pérdida de la respuesta a un cobro. Luego revisa el ticket, la orden de impresión, el historial, una tarjeta rechazada, una entrega pendiente, una anulación y el cierre de caja. También comprueba el ancho de la interfaz en móvil. Puedes indicar la ruta a Chromium mediante la variable `CHROMIUM`.
