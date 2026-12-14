from django.urls import path

from . import integracion, views

urlpatterns = [
    path("integracion/eventos/", integracion.pendientes),
    path("integracion/eventos/<uuid:referencia>/acuse/", integracion.acusar),
    path("sesion/", views.sesion),
    path("sesion/entrar/", views.entrar),
    path("sesion/salir/", views.salir),
    path("articulos/", views.catalogo),
    path("stock/<str:codigo>/", views.stock, name="stock"),
    path("turnos/", views.turnos),
    path("turnos/cerrar/", views.cierre),
    path("ventas/", views.ventas, name="ventas"),
    path("ventas/<int:pk>/", views.ticket),
    path("ventas/<int:pk>/anular/", views.anulacion),
    path("despachos/pendientes/", views.despachos),
]
