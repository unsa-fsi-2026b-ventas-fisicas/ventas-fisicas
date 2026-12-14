"""Prueba del punto de venta en Chromium. Ejecutar con la interfaz compilada."""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

RAIZ = Path(__file__).resolve().parent.parent
MANAGE = str(RAIZ / "backend/manage.py")


def recorrido(url):
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"),
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        page = browser.new_page(viewport={"width": 1440, "height": 960}, locale="es-PE")
        errores = []
        page.on("pageerror", lambda e: errores.append(str(e)))
        page.goto(url)
        page.get_by_label("Usuario", exact=True).fill("cajero")
        page.get_by_label("Contraseña").fill("prueba-caja-local")
        page.get_by_role("button", name="Ingresar a caja").click()
        page.get_by_label("Fondo inicial").fill("100.00")
        page.get_by_role("button", name="Abrir turno").click()
        buscar = page.get_by_label("Buscar o escanear artículo")
        buscar.fill("200000000001")
        buscar.press("Enter")
        page.get_by_role("button", name="Agregar Teclado", exact=True).click()
        page.reload()
        expect(page.get_by_role("button", name="Cobrar S/ 106.20")).to_be_visible()
        page.get_by_label("Monto recibido").fill("110")
        if os.getenv("POS_CAPTURA"):
            page.screenshot(path=os.environ["POS_CAPTURA"], full_page=True)

        # El servidor completa la primera venta pero su respuesta se pierde.
        def perder_respuesta(route):
            response = route.fetch()
            assert response.status == 201
            route.abort()

        page.route("**/api/ventas/", perder_respuesta, times=1)
        page.get_by_role("button", name="Cobrar S/ 106.20").click()
        page.get_by_role("button", name="Reintentar el mismo cobro").click()
        ticket = page.get_by_role("dialog")
        expect(ticket).to_contain_text("VF-000001")
        expect(ticket).to_contain_text("S/ 3.80")
        page.evaluate("window.print = () => { window.impreso = true; }")
        page.get_by_role("button", name="Imprimir ticket").click()
        assert page.evaluate("window.impreso")
        page.emulate_media(media="print")
        expect(page.locator(".side")).to_be_hidden()
        expect(ticket.get_by_text("VF-000001", exact=True)).to_be_visible()
        assert len(page.pdf()) > 2000
        page.emulate_media(media="screen")
        page.get_by_label("Cerrar ticket").click()
        page.get_by_role("button", name="Historial", exact=True).click()
        expect(page.locator("tbody tr")).to_have_count(1)
        page.get_by_role("button", name="Caja", exact=True).click()
        page.get_by_role("button", name="Agregar Mouse", exact=True).click()
        page.get_by_role("button", name="Tarjeta demo").click()
        page.get_by_label("Resultado del POS simulado").select_option("no")
        page.get_by_role("button", name="Cobrar S/ 29.50").click()
        expect(page.get_by_role("alert")).to_contain_text("rechazada")
        page.get_by_label("Resultado del POS simulado").select_option("si")
        page.locator("summary").click()
        page.get_by_label("Nombre del cliente").fill("Ana")
        page.get_by_label("Solicitar entrega a domicilio").check()
        page.get_by_label("Dirección de entrega").fill("Calle 10")
        page.get_by_role("button", name="Cobrar S/ 29.50").click()
        expect(ticket).to_contain_text("Despacho pendiente")
        page.get_by_role("button", name="Anular venta").click()
        page.get_by_label("Motivo", exact=True).fill("Error en selección")
        page.get_by_role("button", name="Confirmar anulación").click()
        expect(ticket).to_contain_text("ANULADA")
        page.get_by_label("Cerrar ticket").click()
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_role("button", name="Turnos", exact=True).click()
        page.get_by_label("Efectivo contado al cierre").fill("206.20")
        page.get_by_role("button", name="Confirmar cierre").click()
        expect(page.get_by_role("cell", name="S/ 0.00", exact=True)).to_be_visible()
        page.get_by_role("button", name="Cerrar sesión").click()
        expect(page.get_by_role("heading", name="Acceso a caja")).to_be_visible()
        assert not errores, errores
        browser.close()


def main():
    if not (RAIZ / "frontend/dist/index.html").is_file():
        raise SystemExit("Compila el frontend con npm run build.")
    with tempfile.TemporaryDirectory() as carpeta:
        env = os.environ | {
            "DB_ENGINE": "sqlite",
            "SQLITE_PATH": str(Path(carpeta) / "prueba.sqlite3"),
            "CAJA_PASSWORD": "prueba-caja-local",
            "DJANGO_DEBUG": "True",
        }
        for comando in ("migrate", "preparar_caja"):
            subprocess.run([sys.executable, MANAGE, comando], env=env, check=True)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            puerto = sock.getsockname()[1]
        url = f"http://127.0.0.1:{puerto}"
        servidor = subprocess.Popen(
            [sys.executable, MANAGE, "runserver", f"127.0.0.1:{puerto}", "--noreload"],
            env=env,
        )
        try:
            for _ in range(60):
                try:
                    with urllib.request.urlopen(url + "/api/sesion/", timeout=1):
                        break
                except OSError:
                    time.sleep(0.2)
            recorrido(url)
        finally:
            servidor.terminate()
            servidor.wait(timeout=10)
    print("Recorrido de caja completado en Chromium.")


if __name__ == "__main__":
    main()
