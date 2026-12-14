import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class Caja(models.Model):
    # Una terminal por empresa en esta entrega. La sesión determina la empresa.
    empresa = models.CharField(max_length=80, unique=True)
    nombre = models.CharField(max_length=60, default="Caja 01")


class Perfil(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil_caja"
    )
    caja = models.ForeignKey(Caja, on_delete=models.PROTECT)


class Turno(models.Model):
    caja = models.ForeignKey(Caja, on_delete=models.PROTECT)
    operador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    apertura = models.DateTimeField(auto_now_add=True)
    cierre = models.DateTimeField(null=True, blank=True)
    fondo = models.DecimalField(max_digits=12, decimal_places=2)
    contado = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["caja"],
                condition=Q(cierre__isnull=True),
                name="un_turno_abierto_por_caja",
            )
        ]


class ArticuloDemo(models.Model):
    caja = models.ForeignKey(Caja, on_delete=models.PROTECT)
    codigo = models.CharField(max_length=30)
    barras = models.CharField(max_length=32)
    descripcion = models.CharField(max_length=120)
    familia = models.CharField(max_length=60)
    precio = models.DecimalField(max_digits=10, decimal_places=2)
    disponible = models.PositiveIntegerField()

    class Meta:
        ordering = ["codigo"]
        constraints = [
            models.UniqueConstraint(
                fields=["caja", "codigo"], name="codigo_por_empresa"
            ),
            models.UniqueConstraint(
                fields=["caja", "barras"], name="barras_por_empresa"
            ),
        ]


class Venta(models.Model):
    ESTADOS = [(v, v.title()) for v in ("CONFIRMADA", "PENDIENTE", "PAGADA", "ANULADA")]
    fecha = models.DateTimeField(auto_now_add=True)
    cliente = models.CharField(max_length=120, default="Cliente de mostrador")
    cliente_ref = models.CharField(max_length=40, blank=True)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    igv = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    estado = models.CharField(max_length=20, choices=ESTADOS, default="CONFIRMADA")
    solicitar_despacho = models.BooleanField(default=False)
    direccion = models.CharField(max_length=220, blank=True)
    caja = models.ForeignKey(Caja, on_delete=models.PROTECT, null=True)
    turno = models.ForeignKey(
        Turno, on_delete=models.PROTECT, null=True, related_name="ventas"
    )
    clave = models.UUIDField(null=True)
    huella = models.CharField(max_length=64, blank=True)
    medio = models.CharField(max_length=12, blank=True)
    recibido = models.DecimalField(max_digits=12, decimal_places=2, null=True)
    vuelto = models.DecimalField(max_digits=12, decimal_places=2, null=True)
    referencia = models.CharField(max_length=70, blank=True)
    almacen_integrado = models.BooleanField(default=False)
    almacen_anulacion_pendiente = models.BooleanField(default=False)
    motivo_anulacion = models.CharField(max_length=180, blank=True)
    fecha_anulacion = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["caja", "clave"], name="venta_idempotente_por_caja"
            )
        ]
        indexes = [models.Index(fields=["caja", "fecha"], name="venta_empresa_fecha")]

    @property
    def ticket(self):
        return f"VF-{self.pk:06d}"

    @property
    def despacho(self):
        if self.estado == "ANULADA" and self.solicitar_despacho:
            return "CANCELADO"
        return "PENDIENTE" if self.solicitar_despacho else "MOSTRADOR"

    def __str__(self):
        return f"Venta {self.id} - {self.estado}"


class DetalleVenta(models.Model):
    venta = models.ForeignKey(Venta, related_name="items", on_delete=models.CASCADE)
    articulo_codigo = models.CharField(max_length=30)
    descripcion = models.CharField(max_length=120)
    cantidad = models.PositiveIntegerField()
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    importe = models.DecimalField(max_digits=10, decimal_places=2)


class AccesoERP(models.Model):
    caja = models.ForeignKey(Caja, on_delete=models.CASCADE)
    destino = models.CharField(max_length=20)
    huella = models.CharField(max_length=64, unique=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["caja", "destino"], name="credencial_por_consumidor"
            )
        ]


class EventoERP(models.Model):
    referencia = models.UUIDField(default=uuid.uuid4, unique=True)
    venta = models.ForeignKey(Venta, on_delete=models.PROTECT)
    destino = models.CharField(max_length=20)
    tipo = models.CharField(max_length=32)
    datos = models.JSONField()
    recibido = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["venta", "destino", "tipo"], name="evento_unico_por_operacion"
            )
        ]
        indexes = [
            models.Index(
                fields=["destino", "recibido", "id"], name="erp_pendientes_destino"
            )
        ]
