import hashlib
import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import close_old_connections, connection
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from .caja import Incidencia, registrar
from .models import (
    AccesoERP,
    ArticuloDemo,
    Caja,
    DetalleVenta,
    EventoERP,
    Perfil,
    Turno,
    Venta,
)


def preparar(empresa="Tienda", usuario="cajera"):
    caja = Caja.objects.create(empresa=empresa)
    user = get_user_model().objects.create_user(usuario, password="clave-de-prueba")
    Perfil.objects.create(caja=caja, usuario=user)
    ArticuloDemo.objects.create(
        caja=caja,
        codigo="ART001",
        barras="1001",
        descripcion="Teclado",
        familia="Periféricos",
        precio="45.00",
        disponible=10,
    )
    return caja, user


@override_settings(SIMULAR_FALLOS=True)
class CajaTests(TestCase):
    def setUp(self):
        self.caja, self.user = preparar()
        self.client = APIClient()
        self.client.force_login(self.user)
        self.turno = self.client.post(
            "/api/turnos/", {"fondo": "100"}, format="json"
        ).data["id"]
        self.body = {
            "clave": str(uuid.uuid4()),
            "turno": self.turno,
            "medio": "EFECTIVO",
            "recibido": "110.00",
            "items": [{"articulo_codigo": "ART001", "cantidad": 2}],
        }

    def cobrar(self, **datos):
        return self.client.post("/api/ventas/", self.body | datos, format="json")

    def stock(self):
        return ArticuloDemo.objects.get(caja=self.caja, codigo="ART001").disponible

    def test_cobro_efectivo_y_ticket(self):
        v = self.cobrar()
        self.assertEqual(v.status_code, 201)
        self.assertEqual(
            [v.data[k] for k in ("subtotal", "igv", "total", "vuelto")],
            ["90.00", "16.20", "106.20", "3.80"],
        )
        self.assertEqual(self.stock(), 8)
        self.assertEqual(
            self.client.get(f"/api/ventas/{v.data['id']}/").data["ticket"],
            v.data["ticket"],
        )

    def test_autoridad_del_precio(self):
        self.body["items"][0]["precio_unitario"] = "0.01"
        self.assertEqual(self.cobrar().data["total"], "106.20")

    def test_precio_actualizado_requiere_confirmar(self):
        self.assertEqual(self.cobrar(total_esperado="2.00").status_code, 409)
        self.assertEqual(self.stock(), 10)

    def test_reintento_tras_cierre(self):
        a = self.cobrar()
        self.client.post(
            "/api/turnos/cerrar/",
            {"turno": self.turno, "contado": "206.20"},
            format="json",
        )
        b = self.cobrar()
        self.assertEqual((b.status_code, b.data["id"]), (200, a.data["id"]))
        self.assertEqual((self.stock(), Venta.objects.count()), (8, 1))

    def test_reutilizacion_incompatible(self):
        self.cobrar()
        self.assertEqual(self.cobrar(cliente="Otra persona").status_code, 409)
        self.assertEqual(Venta.objects.count(), 1)

    def test_sin_saldo_y_articulos_repetidos(self):
        self.assertEqual(self.cobrar(recibido="1.00").status_code, 400)
        self.assertEqual(self.cobrar(items=self.body["items"] * 2).status_code, 400)
        self.assertEqual(
            self.cobrar(
                items=[{"articulo_codigo": "ART001", "cantidad": 0}]
            ).status_code,
            400,
        )
        self.assertEqual(self.stock(), 10)

    def test_stock_y_caida(self):
        for modo, estado in [("insuficiente", 409), ("caido", 503)]:
            r = self.client.post(
                "/api/ventas/", self.body, format="json", HTTP_X_MOCK_STOCK_MODE=modo
            )
            self.assertEqual(r.status_code, estado)
        self.assertEqual(self.stock(), 10)
        self.assertFalse(Venta.objects.exists())

    def test_rollback_si_falla_el_detalle(self):
        with patch.object(
            DetalleVenta.objects,
            "bulk_create",
            side_effect=RuntimeError("fallo de escritura"),
        ):
            with self.assertRaises(RuntimeError):
                self.cobrar()
        self.assertEqual((self.stock(), Venta.objects.count()), (10, 0))

    def test_tarjeta_rechazada_y_aprobada(self):
        self.assertEqual(
            self.cobrar(medio="TARJETA", tarjeta_aprobada=False).status_code, 409
        )
        self.assertEqual(self.stock(), 10)
        r = self.cobrar(medio="TARJETA", recibido="106.20")
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.data["referencia"].startswith("SIM-"))
        t = self.client.get("/api/turnos/").data["actual"]
        self.assertEqual((t["tarjeta"], t["esperado"]), ("106.20", "100.00"))

    def test_turno_doble_y_cierre(self):
        self.assertEqual(
            self.client.post("/api/turnos/", {"fondo": "0"}, format="json").status_code,
            409,
        )
        self.cobrar()
        cierre = self.client.post(
            "/api/turnos/cerrar/",
            {"turno": self.turno, "contado": "205.20"},
            format="json",
        )
        self.assertEqual(cierre.data["diferencia"], "-1.00")
        self.assertEqual(self.cobrar(clave=str(uuid.uuid4())).status_code, 409)

    def test_anular_dos_veces(self):
        v = self.cobrar().data
        ruta = f"/api/ventas/{v['id']}/anular/"
        for _ in range(2):
            self.assertEqual(
                self.client.post(
                    ruta, {"motivo": "Error de digitación"}, format="json"
                ).data["estado"],
                "ANULADA",
            )
        self.assertEqual(self.stock(), 10)
        self.assertEqual(
            self.client.get("/api/turnos/").data["actual"]["esperado"], "100.00"
        )

    def test_entrega_opcional(self):
        self.assertEqual(self.cobrar(solicitar_despacho=True).status_code, 400)
        venta = self.cobrar(
            solicitar_despacho=True, cliente="Ana", direccion="Calle 10"
        ).data
        self.assertEqual(venta["despacho"], "PENDIENTE")
        self.assertEqual(
            self.client.get("/api/despachos/pendientes/").data[0]["direccion"],
            "Calle 10",
        )
        self.client.post(
            f"/api/ventas/{venta['id']}/anular/",
            {"motivo": "Cliente cancela"},
            format="json",
        )
        self.assertEqual(self.client.get("/api/despachos/pendientes/").data, [])

    def test_aislamiento_y_autenticacion(self):
        id_venta = self.cobrar().data["id"]
        _, otro = preparar("Otra empresa", "otro")
        self.client.force_login(otro)
        self.assertEqual(self.client.get("/api/ventas/").data, [])
        self.assertEqual(self.client.get(f"/api/ventas/{id_venta}/").status_code, 404)
        self.assertEqual(self.cobrar().status_code, 409)
        self.client.logout()
        self.assertEqual(self.client.get("/api/ventas/").status_code, 403)

    def test_operador_distinto_misma_caja(self):
        user = get_user_model().objects.create_user("segundo")
        Perfil.objects.create(caja=self.caja, usuario=user)
        self.client.force_login(user)
        self.assertEqual(self.cobrar().status_code, 409)
        self.assertEqual(
            self.client.post(
                "/api/turnos/cerrar/",
                {"turno": self.turno, "contado": "0"},
                format="json",
            ).status_code,
            409,
        )

    def test_eventos_reintento_anulacion_y_recepcion(self):
        venta = self.cobrar().data
        self.cobrar()
        self.assertEqual(EventoERP.objects.count(), 2)
        huella = hashlib.sha256(b"consumidor-prueba").hexdigest()
        AccesoERP.objects.create(caja=self.caja, destino="ALMACEN", huella=huella)
        ruta = "/api/integracion/eventos/"
        self.assertEqual(self.client.get(ruta).status_code, 403)
        headers = {"HTTP_AUTHORIZATION": "Bearer consumidor-prueba"}
        evento = self.client.get(ruta, **headers).json()[0]
        self.assertEqual(evento["tipo"], "SALIDA_SOLICITADA")
        self.assertEqual(
            evento["datos"]["articulos"], [{"codigo": "ART001", "cantidad": 2}]
        )
        self.assertNotIn("direccion", evento["datos"])
        for _ in range(2):
            self.assertEqual(
                self.client.post(
                    ruta + evento["evento_id"] + "/acuse/", {}, format="json", **headers
                ).status_code,
                204,
            )
        self.assertEqual(self.client.get(ruta, **headers).json(), [])
        self.client.post(
            f"/api/ventas/{venta['id']}/anular/",
            {"motivo": "Registro incorrecto"},
            format="json",
        )
        self.assertEqual(
            self.client.get(ruta, **headers).json()[0]["tipo"], "REVERSION_SOLICITADA"
        )

    def test_eventos_aislados_por_empresa_y_destino(self):
        self.cobrar(solicitar_despacho=True, cliente="Ana", direccion="Calle 10")
        otra, _ = preparar("Otra tienda", "otro")
        for empresa, destino, clave in [
            (otra, "DISTRIBUCION", "otra"),
            (self.caja, "INGRESOS", "ingresos"),
        ]:
            AccesoERP.objects.create(
                caja=empresa,
                destino=destino,
                huella=hashlib.sha256(clave.encode()).hexdigest(),
            )
        despacho = EventoERP.objects.get(destino="DISTRIBUCION")
        url = "/api/integracion/eventos/"
        for clave in ("otra", "ingresos"):
            self.assertEqual(
                self.client.post(
                    f"{url}{despacho.referencia}/acuse/",
                    {},
                    format="json",
                    HTTP_AUTHORIZATION="Bearer " + clave,
                ).status_code,
                404,
            )
        self.assertEqual(
            self.client.get(url, HTTP_AUTHORIZATION="Bearer otra").json(), []
        )

    def test_login_exige_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        cred = {"usuario": "cajera", "clave": "clave-de-prueba"}
        self.assertEqual(
            client.post("/api/sesion/entrar/", cred, format="json").status_code, 403
        )
        client.get("/api/sesion/")
        token = client.cookies["csrftoken"].value
        self.assertEqual(
            client.post(
                "/api/sesion/entrar/", cred, format="json", HTTP_X_CSRFTOKEN=token
            ).status_code,
            200,
        )


@skipUnless(
    connection.vendor == "postgresql", "Prueba de bloqueo entre conexiones PostgreSQL"
)
class ConcurrenciaTests(TransactionTestCase):
    def setUp(self):
        self.caja, self.user = preparar()
        self.turno = Turno.objects.create(caja=self.caja, operador=self.user, fondo=0)

    def correr(self, claves):
        barrera = Barrier(2)

        def intento(clave):
            close_old_connections()
            try:
                caja = Caja.objects.get(pk=self.caja.pk)
                user = get_user_model().objects.get(pk=self.user.pk)
                datos = {
                    "turno": self.turno.pk,
                    "clave": clave,
                    "cliente": "Cliente",
                    "cliente_ref": "",
                    "medio": "EFECTIVO",
                    "recibido": Decimal("500"),
                    "tarjeta_aprobada": True,
                    "solicitar_despacho": False,
                    "direccion": "",
                    "items": [{"articulo_codigo": "ART001", "cantidad": 8}],
                }
                barrera.wait(timeout=10)
                _, creada = registrar(caja, user, datos, "normal")
                return 201 if creada else 200
            except Incidencia as e:
                return e.status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            estados = sorted(pool.map(intento, claves))
        self.assertEqual(Venta.objects.count(), 1)
        self.assertEqual(ArticuloDemo.objects.get(caja=self.caja).disponible, 2)
        return estados

    def test_dos_solicitudes_mismas_unidades(self):
        self.assertEqual(self.correr([uuid.uuid4(), uuid.uuid4()]), [201, 409])

    def test_dos_solicitudes_misma_clave(self):
        self.assertEqual(self.correr([uuid.UUID(int=1)] * 2), [200, 201])
