import hashlib
import json
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone
from rest_framework.exceptions import APIException

from .integracion import encolar
from . import almacen
from .models import ArticuloDemo, Caja, DetalleVenta, Turno, Venta

CENTAVO = Decimal("0.01")
IGV = Decimal("0.18")


class Incidencia(APIException):
    def __init__(self, estado, codigo, detalle):
        self.status_code = estado
        super().__init__({"error": codigo, "detalle": detalle})


def bloquear_caja(caja):
    return Caja.objects.select_for_update().get(pk=caja.pk)


def turno_propio(caja, operador, turno_id):
    turno = Turno.objects.filter(
        id=turno_id, caja=caja, operador=operador, cierre__isnull=True
    ).first()
    if not turno:
        raise Incidencia(
            409,
            "TURNO_INACTIVO",
            "El cajero necesita un turno propio abierto en esta caja.",
        )
    return turno


def resumen(turno):
    ventas = turno.ventas.filter(estado="PAGADA")
    totales = dict(ventas.values_list("medio").annotate(monto=Sum("total")))
    efectivo = totales.get("EFECTIVO", Decimal("0.00")).quantize(CENTAVO)
    tarjeta = totales.get("TARJETA", Decimal("0.00")).quantize(CENTAVO)
    esperado = turno.fondo + efectivo
    return {
        "id": turno.id,
        "operador": turno.operador.username,
        "apertura": turno.apertura,
        "cierre": turno.cierre,
        "fondo": str(turno.fondo),
        "contado": str(turno.contado) if turno.contado is not None else None,
        "efectivo": str(efectivo),
        "tarjeta": str(tarjeta),
        "esperado": str(esperado),
        "operaciones": ventas.count(),
        "anuladas": turno.ventas.filter(estado="ANULADA").count(),
        "diferencia": str(turno.contado - esperado)
        if turno.contado is not None
        else None,
    }


@transaction.atomic
def abrir(caja, operador, fondo):
    bloquear_caja(caja)
    if Turno.objects.filter(caja=caja, cierre__isnull=True).exists():
        raise Incidencia(409, "CAJA_ABIERTA", "La caja ya tiene un turno abierto.")
    return Turno.objects.create(caja=caja, operador=operador, fondo=fondo)


@transaction.atomic
def cerrar(caja, operador, datos):
    bloquear_caja(caja)
    turno = turno_propio(caja, operador, datos["turno"])
    if Venta.objects.filter(turno=turno, almacen_integrado=True, estado="PENDIENTE").exists() or Venta.objects.filter(turno=turno, almacen_anulacion_pendiente=True).exists():
        raise Incidencia(409, "OPERACION_PENDIENTE", "Resuelve el cobro o la anulación pendiente antes de cerrar el turno.")
    turno.cierre = timezone.now()
    turno.contado = datos["contado"]
    turno.save(update_fields=["cierre", "contado"])
    return turno


def verificar_modo(modo):
    if modo == "caido":
        raise Incidencia(
            503,
            "ALMACEN_NO_DISPONIBLE",
            "El servicio de Almacén simulado no está disponible.",
        )


def cobro_efectivo(datos, total):
    if datos["recibido"] < total:
        raise Incidencia(
            400, "EFECTIVO_INSUFICIENTE", "El efectivo recibido es menor que el total."
        )
    return datos["recibido"], datos["recibido"] - total, ""


def cobro_tarjeta(datos, total):
    if not datos["tarjeta_aprobada"]:
        raise Incidencia(
            409,
            "PAGO_RECHAZADO",
            "Tarjeta de demostración rechazada. Puedes cambiar el medio de pago.",
        )
    return total, Decimal("0.00"), f"SIM-{str(datos['clave']).upper()}"


MEDIOS = {"EFECTIVO": cobro_efectivo, "TARJETA": cobro_tarjeta}


def registrar(caja, operador, datos, modo):
    venta, creada = _preparar_venta(caja, operador, datos, modo)
    if venta.almacen_integrado and venta.estado == "PENDIENTE":
        venta = confirmar_almacen(venta.pk)
    return venta, creada


@transaction.atomic
def _preparar_venta(caja, operador, datos, modo):
    bloquear_caja(caja)
    huella = hashlib.sha256(
        json.dumps(datos, default=str, sort_keys=True).encode()
    ).hexdigest()
    anterior = Venta.objects.filter(caja=caja, clave=datos["clave"]).first()
    if anterior:
        if anterior.huella != huella or anterior.turno.operador_id != operador.id:
            raise Incidencia(
                409,
                "CLAVE_REUTILIZADA",
                "La referencia ya corresponde a otra operación.",
            )
        return anterior, False
    turno = turno_propio(caja, operador, datos["turno"])
    verificar_modo(modo)
    integrado = almacen.activo()
    if Venta.objects.filter(caja=caja, almacen_integrado=True, estado="PENDIENTE").exists() or Venta.objects.filter(caja=caja, almacen_anulacion_pendiente=True).exists():
        raise Incidencia(409, "OPERACION_PENDIENTE", "Recupera primero la operación pendiente de esta caja.")
    codigos = [item["articulo_codigo"] for item in datos["items"]]
    articulos = {
        a.codigo: a
        for a in ArticuloDemo.objects.select_for_update()
        .filter(caja=caja, codigo__in=codigos)
        .order_by("codigo")
    }
    subtotal = Decimal("0.00")
    lineas = []
    for item in datos["items"]:
        codigo, cantidad = item["articulo_codigo"], item["cantidad"]
        articulo = articulos.get(codigo)
        if not articulo:
            raise Incidencia(
                404, "ARTICULO_NO_ENCONTRADO", f"Artículo desconocido: {codigo}."
            )
        disponible = (
            min(1, articulo.disponible)
            if modo == "insuficiente"
            else articulo.disponible
        )
        if (not integrado or modo == "insuficiente") and cantidad > disponible:
            raise Incidencia(
                409,
                "STOCK_INSUFICIENTE",
                f"{articulo.descripcion}: quedan {disponible} unidades.",
            )
        importe = articulo.precio * cantidad
        subtotal += importe
        lineas.append(
            DetalleVenta(
                articulo_codigo=codigo,
                descripcion=articulo.descripcion,
                cantidad=cantidad,
                precio_unitario=articulo.precio,
                importe=importe,
            )
        )
    igv = (subtotal * IGV).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    total = subtotal + igv
    if total > Decimal("99999999.99"):
        raise Incidencia(
            400, "IMPORTE_EXCEDIDO", "El importe supera el límite de una venta."
        )
    if datos.get("total_esperado", total) != total:
        raise Incidencia(
            409,
            "TOTAL_ACTUALIZADO",
            "El total cambió. Revisa el precio antes de cobrar.",
        )
    recibido, vuelto, referencia = MEDIOS[datos["medio"]](datos, total)
    if datos["medio"] == "TARJETA" and datos["recibido"] != total:
        raise Incidencia(
            409,
            "TOTAL_ACTUALIZADO",
            "El total cambió. Actualiza los artículos antes de cobrar.",
        )
    venta = Venta.objects.create(
        caja=caja,
        turno=turno,
        clave=datos["clave"],
        huella=huella,
        cliente=datos["cliente"],
        cliente_ref=datos["cliente_ref"],
        subtotal=subtotal,
        igv=igv,
        total=total,
        estado="PENDIENTE" if integrado else "PAGADA",
        almacen_integrado=integrado,
        medio=datos["medio"],
        recibido=recibido,
        vuelto=vuelto,
        referencia=referencia,
        solicitar_despacho=datos["solicitar_despacho"],
        direccion=datos["direccion"],
    )
    for linea in lineas:
        linea.venta = venta
        if not integrado:
            ArticuloDemo.objects.filter(pk=articulos[linea.articulo_codigo].pk).update(
                disponible=F("disponible") - linea.cantidad
            )
    DetalleVenta.objects.bulk_create(lineas)
    if not integrado:
        encolar(venta, lineas)
    return venta, True


def confirmar_almacen(venta_id):
    rechazo = None
    with transaction.atomic():
        venta = Venta.objects.filter(pk=venta_id).first()
        if not venta:
            raise Incidencia(409, "OPERACION_RECHAZADA", "La operación ya no está pendiente.")
        bloquear_caja(venta.caja)
        venta = Venta.objects.select_for_update().filter(pk=venta_id).first()
        if not venta:
            raise Incidencia(409, "OPERACION_RECHAZADA", "La operación ya no está pendiente.")
        if venta.estado != "PENDIENTE" or not venta.almacen_integrado:
            return venta
        lineas = list(venta.items.all())
        try:
            almacen.movimiento(venta, lineas)
        except almacen.AlmacenRechazo as exc:
            # Almacén certifica que la operación no fue aplicada. No emitir ticket.
            venta.delete()
            rechazo = exc
        else:
            venta.estado = "PAGADA"
            venta.save(update_fields=["estado"])
            encolar(venta, lineas)
    if rechazo is not None:
        raise rechazo
    return venta


def anular(caja, operador, venta_id, motivo):
    venta = _preparar_anulacion(caja, operador, venta_id, motivo)
    if venta.almacen_anulacion_pendiente:
        venta = confirmar_anulacion_almacen(venta.pk)
    return venta


@transaction.atomic
def _preparar_anulacion(caja, operador, venta_id, motivo):
    bloquear_caja(caja)
    venta = Venta.objects.filter(caja=caja, pk=venta_id).first()
    if not venta:
        raise Incidencia(404, "VENTA_DESCONOCIDA", "Ticket inexistente.")
    turno_propio(caja, operador, venta.turno_id)
    if venta.estado == "ANULADA":
        return venta
    if venta.estado != "PAGADA":
        raise Incidencia(
            409,
            "ESTADO_INVALIDO",
            "Solo se puede anular un ticket pagado en el turno actual.",
        )
    if venta.almacen_integrado:
        if not venta.almacen_anulacion_pendiente:
            if Venta.objects.filter(caja=caja, almacen_integrado=True, estado="PENDIENTE").exists() or Venta.objects.filter(caja=caja, almacen_anulacion_pendiente=True).exists():
                raise Incidencia(409, "OPERACION_PENDIENTE", "Recupera primero la operación pendiente de esta caja.")
            venta.almacen_anulacion_pendiente = True
            venta.motivo_anulacion = motivo
            venta.save(update_fields=["almacen_anulacion_pendiente", "motivo_anulacion"])
        return venta
    lineas = list(venta.items.all())
    for item in lineas:
        articulo = ArticuloDemo.objects.get(caja=caja, codigo=item.articulo_codigo)
        ArticuloDemo.objects.filter(pk=articulo.pk).update(
            disponible=F("disponible") + item.cantidad
        )
    venta.estado = "ANULADA"
    venta.motivo_anulacion = motivo
    venta.fecha_anulacion = timezone.now()
    venta.save(update_fields=["estado", "motivo_anulacion", "fecha_anulacion"])
    encolar(venta, lineas)
    return venta


def confirmar_anulacion_almacen(venta_id):
    rechazo = None
    with transaction.atomic():
        venta = Venta.objects.filter(pk=venta_id).first()
        if not venta:
            raise Incidencia(409, "OPERACION_RECHAZADA", "La operación ya no está pendiente.")
        bloquear_caja(venta.caja)
        venta = Venta.objects.select_for_update().filter(pk=venta_id).first()
        if not venta:
            raise Incidencia(409, "OPERACION_RECHAZADA", "La operación ya no está pendiente.")
        if not venta.almacen_anulacion_pendiente:
            return venta
        lineas = list(venta.items.all())
        try:
            almacen.movimiento(venta, lineas, anular=True)
        except almacen.AlmacenRechazo as exc:
            venta.almacen_anulacion_pendiente = False
            venta.motivo_anulacion = ""
            venta.save(update_fields=["almacen_anulacion_pendiente", "motivo_anulacion"])
            rechazo = exc
        else:
            venta.estado = "ANULADA"
            venta.fecha_anulacion = timezone.now()
            venta.almacen_anulacion_pendiente = False
            venta.save(update_fields=["estado", "fecha_anulacion", "almacen_anulacion_pendiente"])
            encolar(venta, lineas)
    if rechazo is not None:
        raise rechazo
    return venta
