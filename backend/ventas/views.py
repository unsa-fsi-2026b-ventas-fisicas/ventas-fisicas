import json
from datetime import date

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_POST
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from . import caja as caja_ops, almacen
from .models import ArticuloDemo, Perfil, Turno, Venta
from .serializers import (
    AnulacionSerializer,
    AperturaSerializer,
    ArticuloSerializer,
    CierreSerializer,
    CobroSerializer,
    VentaSerializer,
)


def mi_caja(request):
    perfil = Perfil.objects.select_related("caja").filter(usuario=request.user).first()
    if not perfil:
        raise PermissionDenied("El usuario no tiene una caja asignada.")
    return perfil.caja


def sesion_actual(request):
    if not request.user.is_authenticated:
        return {"usuario": None}
    caja = mi_caja(request)
    return {
        "usuario": request.user.username,
        "empresa": caja.empresa,
        "caja": caja.nombre,
        "caja_id": caja.pk,
    }


@ensure_csrf_cookie
@api_view(["GET"])
@permission_classes([AllowAny])
def sesion(request):
    return Response(sesion_actual(request))


@require_POST
@csrf_protect
def entrar(request):
    try:
        datos = json.loads(request.body)
    except (TypeError, ValueError):
        return JsonResponse({"detalle": "Solicitud inválida."}, status=400)
    if not isinstance(datos, dict) or not all(
        isinstance(datos.get(k), str) for k in ("usuario", "clave")
    ):
        return JsonResponse({"detalle": "Indica usuario y contraseña."}, status=400)
    usuario = authenticate(request, username=datos["usuario"], password=datos["clave"])
    if not usuario or not Perfil.objects.filter(usuario=usuario).exists():
        return JsonResponse(
            {"detalle": "Revisa el usuario y la contraseña de caja."}, status=403
        )
    login(request, usuario)
    return JsonResponse(sesion_actual(request))


@api_view(["POST"])
def salir(request):
    logout(request)
    return Response(status=204)


def validar(clase, request):
    serializer = clase(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def modo_stock(request):
    return (
        request.headers.get("X-Mock-Stock-Mode", "normal")
        if settings.SIMULAR_FALLOS
        else "normal"
    )


@api_view(["GET"])
def catalogo(request):
    caja = mi_caja(request)
    datos = ArticuloDemo.objects.filter(caja=caja)
    salida = ArticuloSerializer(datos, many=True).data
    if almacen.activo():
        disponibles = almacen.stock(caja)
        for articulo in salida:
            articulo["disponible"] = disponibles.get(articulo["codigo"], 0)
    return Response(salida)


@api_view(["GET"])
def stock(request, codigo):
    modo = modo_stock(request)
    caja_ops.verificar_modo(modo)
    articulo = ArticuloDemo.objects.filter(caja=mi_caja(request), codigo=codigo).first()
    if not articulo:
        return Response(
            {"error": "ARTICULO_NO_ENCONTRADO", "disponible": 0}, status=404
        )
    disponible = almacen.stock(articulo.caja).get(codigo, 0) if almacen.activo() else articulo.disponible
    return Response(
        {
            "ArtCod": codigo,
            "ArtDes": articulo.descripcion,
            "StkCanDis": min(disponible, 1) if modo == "insuficiente" else disponible,
        }
    )


@api_view(["GET", "POST"])
def turnos(request):
    caja = mi_caja(request)
    if request.method == "POST":
        turno = caja_ops.abrir(
            caja, request.user, validar(AperturaSerializer, request)["fondo"]
        )
        return Response(caja_ops.resumen(turno), status=201)
    registros = Turno.objects.filter(caja=caja).select_related("operador")
    actual = registros.filter(cierre__isnull=True).first()
    ultimos = registros.filter(cierre__isnull=False).order_by("-id")[:10]
    return Response(
        {
            "actual": caja_ops.resumen(actual) if actual else None,
            "anteriores": [caja_ops.resumen(t) for t in ultimos],
        }
    )


@api_view(["POST"])
def cierre(request):
    turno = caja_ops.cerrar(
        mi_caja(request), request.user, validar(CierreSerializer, request)
    )
    return Response(caja_ops.resumen(turno))


def historial(caja):
    return (
        Venta.objects.filter(caja=caja).exclude(almacen_integrado=True, estado="PENDIENTE")
        .select_related("turno__operador")
        .prefetch_related("items")
    )


@api_view(["GET", "POST"])
def ventas(request):
    caja = mi_caja(request)
    if request.method == "POST":
        venta, creada = caja_ops.registrar(
            caja, request.user, validar(CobroSerializer, request), modo_stock(request)
        )
        return Response(VentaSerializer(venta).data, status=201 if creada else 200)
    datos = historial(caja).order_by("-id")
    fecha = request.query_params.get("fecha")
    try:
        if fecha:
            datos = datos.filter(fecha__date=date.fromisoformat(fecha))
        pagina = int(request.query_params.get("pagina", "1"))
        if not 1 <= pagina <= 1000000:
            raise ValueError
    except ValueError:
        return Response({"detalle": "Fecha o página inválida."}, status=400)
    inicio = (pagina - 1) * 30
    return Response(VentaSerializer(datos[inicio : inicio + 30], many=True).data)


@api_view(["GET"])
def ticket(request, pk):
    return Response(
        VentaSerializer(get_object_or_404(historial(mi_caja(request)), pk=pk)).data
    )


@api_view(["POST"])
def anulacion(request, pk):
    datos = validar(AnulacionSerializer, request)
    venta = caja_ops.anular(mi_caja(request), request.user, pk, datos["motivo"])
    return Response(VentaSerializer(venta).data)


@api_view(["GET"])
def despachos(request):
    datos = (
        historial(mi_caja(request))
        .filter(solicitar_despacho=True, estado="PAGADA")
        .order_by("id")
    )
    return Response(VentaSerializer(datos, many=True).data)
