import hashlib

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import AccesoERP, EventoERP


def encolar(venta, detalles):
    """Se llama dentro de la misma transacción que crea o anula el ticket."""
    anulada = venta.estado == "ANULADA"
    articulos = [
        {"codigo": linea.articulo_codigo, "cantidad": linea.cantidad}
        for linea in detalles
    ]
    comun = {
        "empresa": venta.caja.empresa,
        "ticket": venta.ticket,
        "canal": "PRESENCIAL",
        "fecha": (venta.fecha_anulacion if anulada else venta.fecha).isoformat(),
        "version": 1,
        "entorno": "ACADEMICO",
    }

    def evento(destino, tipo, datos):
        return EventoERP(venta=venta, destino=destino, tipo=tipo, datos=comun | datos,
                         recibido=timezone.now() if destino == "ALMACEN" and venta.almacen_integrado else None)

    eventos = [
        evento(
            "ALMACEN",
            "REVERSION_SOLICITADA" if anulada else "SALIDA_SOLICITADA",
            {"articulos": articulos},
        ),
        evento(
            "INGRESOS",
            "VENTA_ANULADA" if anulada else "VENTA_PAGADA",
            {
                "total": str(venta.total),
                "subtotal": str(venta.subtotal),
                "igv": str(venta.igv),
                "medio": venta.medio,
                "cliente_ref": venta.cliente_ref,
                "moneda": "PEN",
                "articulos": articulos,
            },
        ),
    ]
    if venta.solicitar_despacho:
        eventos.append(
            evento(
                "DISTRIBUCION",
                "DESPACHO_CANCELADO" if anulada else "DESPACHO_SOLICITADO",
                {
                    "cliente": venta.cliente,
                    "direccion": venta.direccion,
                    "articulos": articulos,
                },
            )
        )
    EventoERP.objects.bulk_create(eventos)


def eventos_del_consumidor(request):
    auth = request.headers.get("Authorization", "").split()
    if len(auth) != 2 or auth[0].lower() != "bearer":
        raise PermissionDenied("Se requiere una credencial de integración.")
    huella = hashlib.sha256(auth[1].encode()).hexdigest()
    acceso = AccesoERP.objects.filter(huella=huella).first()
    if not acceso:
        raise PermissionDenied("Credencial de integración inválida.")
    return EventoERP.objects.filter(
        venta__caja_id=acceso.caja_id, destino=acceso.destino
    )


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def pendientes(request):
    eventos = (
        eventos_del_consumidor(request)
        .filter(recibido__isnull=True)
        .order_by("id")[:100]
    )
    return Response(
        [{"evento_id": e.referencia, "tipo": e.tipo, "datos": e.datos} for e in eventos]
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def acusar(request, referencia):
    eventos = eventos_del_consumidor(request)
    evento = get_object_or_404(eventos, referencia=referencia)
    eventos.filter(pk=evento.pk, recibido__isnull=True).update(recibido=timezone.now())
    return Response(status=204)
