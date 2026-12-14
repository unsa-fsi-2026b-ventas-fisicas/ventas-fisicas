from django.conf import settings
from django.http import FileResponse, HttpResponse
from django.urls import include, path


def inicio(request):
    index = settings.FRONTEND_DIST / "index.html"
    if index.is_file():
        return FileResponse(index.open("rb"), content_type="text/html; charset=utf-8")
    return HttpResponse(
        "API de Ventas Físicas en línea. Inicia Vite o compila el frontend para abrir la caja."
    )


urlpatterns = [path("api/", include("ventas.urls")), path("", inicio)]
