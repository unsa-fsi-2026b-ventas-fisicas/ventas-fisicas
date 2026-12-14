# Backend de Ventas Físicas

Equipo 3 · Tribu 2 · Responsable de backend del equipo: Paulo Estefano Quenta Ahumada.

Django y Django REST Framework atienden las solicitudes de caja. PostgreSQL es la base principal. El inicio rápido usa una base SQLite local para facilitar la demostración desde una laptop. Los dos motores almacenan la cabecera, los detalles, el turno, los medios de pago y los eventos.

## Preparación manual

Desde `backend/`, con Python 3.10 o superior y PostgreSQL en ejecución:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py preparar_caja
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

Define las variables de `.env.example` en el entorno de la terminal. Docker Compose carga la plantilla de la raíz cuando se copia como `.env`. Para SQLite, configura `DB_ENGINE=sqlite`. En fish, usa `set -x DB_ENGINE sqlite` en la sesión de desarrollo. En Windows sustituye `.venv/bin/python` por `.venv\Scripts\python.exe`.

`preparar_caja` pide la contraseña al crear un cajero. Puedes indicar `--usuario` y `--empresa`. Cada usuario pertenece a una empresa con una caja. Al repetir el comando se respetan las claves y las existencias ya utilizadas. El catálogo de demostración parte de 12 artículos.

## Archivos del módulo

| Archivo | Responsabilidad |
| --- | --- |
| `ventas/models.py` y `ventas/migrations/` | Empresa/caja, perfil, turno, inventario de prueba, venta, detalle e integración. |
| `ventas/views.py` y `ventas/serializers.py` | Sesión, autorización, validación, consultas y respuestas. |
| `ventas/caja.py` | Apertura, arqueo, cálculo de importes, estrategias de cobro, idempotencia y anulación. |
| `ventas/stock_mock.py` | Catálogo inicial y escenarios de simulación del primer avance. |
| `ventas/integracion.py` | Creación transaccional, lectura y acuse de eventos para otros módulos. |

El servidor obtiene precios del catálogo de la empresa, suma las líneas y redondea el IGV del subtotal al céntimo. Verifica el total esperado por la caja y el efectivo recibido. Una venta fallida revierte cabecera, detalles, stock y eventos. Una repetición con la misma clave y contenido devuelve el ticket original. Otra operación con esa clave se rechaza. PostgreSQL serializa las operaciones del mismo punto de venta mediante el bloqueo de la caja. SQLite usa transacciones de escritura inmediatas.

Los registros del esquema anterior se conservan con su estado original. Para asignar ventas históricas sin empresa, verifica a quién pertenecen y ejecuta `manage.py preparar_caja --empresa "Local principal" --adoptar-historicas` sobre la base correcta. Esos registros quedan en el historial y fuera del arqueo de los nuevos turnos. Si el esquema ya existía y nunca fue registrado por las migraciones de Django, revisa que coincida con `0001_inicial` antes de usar `migrate --fake-initial`.

## Pruebas

```bash
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python manage.py test ventas
```

La suite crea una base temporal. En PostgreSQL el usuario de pruebas necesita permiso para crear bases. Se cubren efectivo y vuelto, rechazo de tarjeta, errores de stock, reversión de escrituras, recepción de eventos, aislamiento de empresas, autenticación, anulaciones, reintentos y cierre. Dos pruebas usan conexiones PostgreSQL concurrentes. Se omiten al usar SQLite.

Para probar desde el navegador, usa el procedimiento del [frontend](../frontend/README.md). Para revisar los escenarios de Almacén desde un cliente HTTP de desarrollo, define `SIMULAR_FALLOS=true` y envía la cabecera `X-Mock-Stock-Mode` con `normal`, `insuficiente` o `caido`. Los dos últimos permiten comprobar los errores 409 y 503. De forma predeterminada, la API utiliza la cantidad persistida y omite esa cabecera.
