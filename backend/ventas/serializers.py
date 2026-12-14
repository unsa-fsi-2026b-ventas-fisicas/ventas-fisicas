from rest_framework import serializers

from .models import ArticuloDemo, DetalleVenta, Venta


class DetalleVentaSerializer(serializers.ModelSerializer):
    class Meta:
        model = DetalleVenta
        fields = [
            "articulo_codigo",
            "descripcion",
            "cantidad",
            "precio_unitario",
            "importe",
        ]


class VentaSerializer(serializers.ModelSerializer):
    items = DetalleVentaSerializer(many=True, read_only=True)
    operador = serializers.CharField(source="turno.operador.username", default="")

    class Meta:
        model = Venta
        fields = [
            "id",
            "ticket",
            "fecha",
            "cliente",
            "cliente_ref",
            "subtotal",
            "igv",
            "total",
            "estado",
            "solicitar_despacho",
            "direccion",
            "despacho",
            "items",
            "turno",
            "operador",
            "medio",
            "recibido",
            "vuelto",
            "referencia",
            "motivo_anulacion",
            "fecha_anulacion",
        ]


class ArticuloSerializer(serializers.ModelSerializer):
    class Meta:
        model = ArticuloDemo
        fields = ["codigo", "barras", "descripcion", "familia", "precio", "disponible"]


def dinero():
    return serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)


class AperturaSerializer(serializers.Serializer):
    fondo = dinero()


class CierreSerializer(serializers.Serializer):
    turno = serializers.IntegerField(min_value=1)
    contado = dinero()


class LineaEntrada(serializers.Serializer):
    articulo_codigo = serializers.CharField(max_length=30)
    cantidad = serializers.IntegerField(min_value=1, max_value=9999)


class CobroSerializer(serializers.Serializer):
    clave = serializers.UUIDField()
    turno = serializers.IntegerField(min_value=1)
    cliente = serializers.CharField(max_length=120, default="Cliente de mostrador")
    cliente_ref = serializers.CharField(max_length=40, allow_blank=True, default="")
    items = LineaEntrada(many=True, allow_empty=False, max_length=100)
    medio = serializers.ChoiceField(choices=["EFECTIVO", "TARJETA"])
    total_esperado = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, min_value=0
    )
    recibido = dinero()
    tarjeta_aprobada = serializers.BooleanField(default=True)
    solicitar_despacho = serializers.BooleanField(default=False)
    direccion = serializers.CharField(max_length=220, allow_blank=True, default="")

    def validate(self, data):
        codigos = [i["articulo_codigo"] for i in data["items"]]
        if len(set(codigos)) != len(codigos):
            raise serializers.ValidationError(
                "Agrupa las cantidades de un artículo en una línea."
            )
        if data["solicitar_despacho"] and (
            not data["direccion"] or data["cliente"] == "Cliente de mostrador"
        ):
            raise serializers.ValidationError(
                "Para solicitar entrega indica nombre y dirección."
            )
        if not data["solicitar_despacho"]:
            data["direccion"] = ""
        return data


class AnulacionSerializer(serializers.Serializer):
    motivo = serializers.CharField(min_length=3, max_length=180)
