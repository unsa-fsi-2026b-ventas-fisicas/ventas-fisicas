import uuid
from unittest.mock import patch
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from .test_caja import preparar
from .models import ArticuloDemo, EventoERP, Venta
from .almacen import AlmacenIndeterminado, AlmacenRechazo

@override_settings(ALMACEN_URL="http://almacen-test", ALMACEN_TOKEN="test", ALMACEN_EMPRESA="Tienda")
class AlmacenTests(TestCase):
    def setUp(self):
        self.caja,self.user=preparar()
        self.client=APIClient()
        self.client.force_login(self.user)
        self.turno=self.client.post("/api/turnos/",{"fondo":"100"},format="json").data["id"]
        self.body={"clave":str(uuid.uuid4()),"turno":self.turno,"medio":"EFECTIVO","recibido":"110.00","items":[{"articulo_codigo":"ART001","cantidad":2}]}

    def cobrar(self):
        return self.client.post("/api/ventas/",self.body,format="json")

    @patch("ventas.almacen.stock",return_value={"ART001":7})
    def test_stock_remoto(self,_):
        self.assertEqual(self.client.get("/api/stock/ART001/").data["StkCanDis"],7)
        self.assertEqual(self.client.get("/api/articulos/").data[0]["disponible"],7)

    @patch("ventas.almacen.movimiento")
    def test_pendiente_reintento_y_anulacion(self,remoto):
        remoto.side_effect=AlmacenIndeterminado()
        self.assertEqual(self.cobrar().status_code,503)
        v=Venta.objects.get(clave=self.body["clave"])
        self.assertEqual(v.estado,"PENDIENTE")
        self.assertFalse(EventoERP.objects.exists())
        self.assertEqual(self.client.post("/api/turnos/cerrar/",{"turno":self.turno,"contado":"100"},format="json").status_code,409)
        remoto.side_effect=None
        r=self.cobrar()
        self.assertEqual(r.status_code,200,r.data)
        self.assertEqual(r.data["estado"],"PAGADA")
        self.assertEqual(Venta.objects.count(),1)
        self.assertEqual(ArticuloDemo.objects.get(caja=self.caja,codigo="ART001").disponible,10)
        self.assertIsNotNone(EventoERP.objects.get(destino="ALMACEN").recibido)
        self.assertIsNone(EventoERP.objects.get(destino="INGRESOS").recibido)
        ruta=f"/api/ventas/{v.pk}/anular/"
        remoto.side_effect=AlmacenIndeterminado()
        self.assertEqual(self.client.post(ruta,{"motivo":"Prueba"},format="json").status_code,503)
        v.refresh_from_db()
        self.assertTrue(v.almacen_anulacion_pendiente)
        remoto.side_effect=None
        self.assertEqual(self.client.post(ruta,{"motivo":"Prueba"},format="json").data["estado"],"ANULADA")
        self.assertEqual(self.client.post(ruta,{"motivo":"Prueba"},format="json").data["estado"],"ANULADA")
        self.assertEqual(remoto.call_count,4)

    @patch("ventas.almacen.movimiento",side_effect=AlmacenRechazo("Sin stock"))
    def test_rechazo_definitivo(self,_):
        self.assertEqual(self.cobrar().status_code,409)
        self.assertFalse(Venta.objects.exists())
        self.assertFalse(EventoERP.objects.exists())
