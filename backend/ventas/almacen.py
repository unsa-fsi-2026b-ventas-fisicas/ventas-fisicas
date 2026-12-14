"""Cliente servidor a servidor. Nunca expone la credencial al navegador."""
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from django.conf import settings
from rest_framework.exceptions import APIException


class AlmacenIndeterminado(APIException):
    status_code = 503
    default_detail = "No se pudo confirmar con Almacén. Reintenta la misma operación."


class AlmacenRechazo(APIException):
    status_code = 409


def activo():
    return bool(settings.ALMACEN_URL)


def consultar(caja, ruta, datos=None):
    if not activo() or not settings.ALMACEN_TOKEN or caja.empresa != settings.ALMACEN_EMPRESA:
        raise AlmacenIndeterminado("Integración Almacén no configurada para esta caja.")
    req = Request(settings.ALMACEN_URL + "/api/v1/integraciones/pos/" + ruta + "/",
                  data=None if datos is None else json.dumps(datos).encode(),
                  headers={"Authorization": "Bearer " + settings.ALMACEN_TOKEN,
                           "X-POS-Empresa": caja.empresa, "Content-Type": "application/json",
                           "Accept": "application/json"})
    try:
        with urlopen(req, timeout=settings.ALMACEN_TIMEOUT) as r:
            respuesta = json.load(r)
    except HTTPError as exc:
        try:
            body = json.load(exc)
        except (ValueError, OSError):
            body = {}
        if exc.code == 409 and isinstance(body, dict) and body.get("resultado") == "rechazado":
            raise AlmacenRechazo(body.get("detalle", "Almacén rechazó la operación.")) from exc
        raise AlmacenIndeterminado() from exc
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        raise AlmacenIndeterminado() from exc
    if not isinstance(respuesta, dict):
        raise AlmacenIndeterminado()
    return respuesta


def stock(caja):
    try:
        return {l["codigo"]: max(0, int(l["disponible"])) for l in consultar(caja, "stock")["articulos"]}
    except (KeyError, TypeError, ValueError) as exc:
        raise AlmacenIndeterminado() from exc


def movimiento(venta, lineas, anular=False):
    datos = {"clave": str(venta.clave), "ticket": venta.ticket,
             "articulos": [{"codigo": l.articulo_codigo, "cantidad": l.cantidad} for l in lineas]}
    r = consultar(venta.caja, "reversion" if anular else "salida", datos)
    if r.get("resultado") != "aplicado" or not r.get("movimiento_id"):
        raise AlmacenIndeterminado()
    return r
