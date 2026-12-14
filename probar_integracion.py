"""Prueba de extremo a extremo contra la instancia sandbox local. Python 3.10+."""
import argparse
import http.cookiejar
import json
import os
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPCookieProcessor, urlopen
from pathlib import Path


def cargar_env():
    archivo = Path(__file__).with_name(".env")
    if archivo.exists():
        for linea in archivo.read_text(encoding="utf-8").splitlines():
            if "=" in linea and not linea.strip().startswith("#"):
                k,v=linea.split("=",1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def pedir(url, body=None, headers=None, opener=None, esperado=(200, 201)):
    h = {"Accept": "application/json", **(headers or {})}
    if body is not None:
        h["Content-Type"] = "application/json"
    req = Request(url, data=None if body is None else json.dumps(body).encode(), headers=h)
    try:
        r = (opener.open if opener else urlopen)(req, timeout=20)
    except HTTPError as e:
        r = e
    with r:
        status = r.code
        raw = r.read()
        try: data = json.loads(raw) if raw else None
        except ValueError: data = raw.decode(errors="replace")[:250]
    if status not in esperado:
        raise AssertionError(f"HTTP {status}, esperado {esperado}: {url}: {data}")
    return status, data


def check(condicion, mensaje):
    if not condicion:
        raise AssertionError(mensaje)
    print("OK - " + mensaje, flush=True)


def main():
    cargar_env()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ventas", default="http://127.0.0.1:8000")
    p.add_argument("--almacen", default="http://127.0.0.1:8001")
    args = p.parse_args()
    ventas = args.ventas.rstrip("/")+"/api/"
    api = args.almacen.rstrip("/")+"/api/v1/"
    pos = api+"integraciones/pos/"
    token = os.getenv("POS_TOKEN", "pos-local-demo-2026-cambiar-para-produccion")
    h = {"Authorization": "Bearer "+token, "X-POS-Empresa": "Local principal"}
    jar = http.cookiejar.CookieJar()
    op = build_opener(HTTPCookieProcessor(jar))
    def caja(ruta, body=None, esperado=(200,201)):
        csrf = next((c.value for c in jar if c.name == "csrftoken"), "")
        return pedir(ventas+ruta, body, {"X-CSRFToken": csrf}, op, esperado)
    def stock():
        return next(x["disponible"] for x in pedir(pos+"stock/", headers=h)[1]["articulos"] if x["codigo"]=="ART001")
    def stock_caja():
        return caja("stock/ART001/")[1]["StkCanDis"]
    pedir(args.almacen.rstrip("/")+"/health/")
    pedir(pos+"stock/", headers={**h,"Authorization":"Bearer invalido"}, esperado=(403,))
    pedir(pos+"stock/", headers={**h,"X-POS-Empresa":"Otra empresa"}, esperado=(403,))
    check(True,"Almacén activo y credencial/empresa incorrectas rechazadas")
    caja("sesion/")
    caja("sesion/entrar/", {"usuario":"cajero","clave":os.getenv("CAJA_PASSWORD","cajero12345")})
    check(caja("turnos/")[1]["actual"] is None,"Caja sin turno abierto (prueba limpia)")
    inicial=stock()
    check(inicial >= 2 and stock_caja() == inicial, f"Stock real inicial ART001 = {inicial}, coincide en ambos módulos")
    turno=caja("turnos/",{"fondo":"100.00"})[1]["id"]
    clave=str(uuid.uuid4())
    body={"turno":turno,"clave":clave,"medio":"EFECTIVO","recibido":"110.00","total_esperado":"106.20","items":[{"articulo_codigo":"ART001","cantidad":2}]}
    status, venta=caja("ventas/",body,esperado=(201,))
    check(venta["estado"]=="PAGADA" and venta["total"]=="106.20" and venta["vuelto"]=="3.80",f"Venta {venta['ticket']} pagada, total S/106.20, vuelto S/3.80")
    check(stock()==inicial-2 and stock_caja()==inicial-2,"Salida aplicada una vez en Almacén y reflejada en POS")
    check(caja("ventas/",body,esperado=(200,))[1]["id"]==venta["id"] and stock()==inicial-2,"Repetir el mismo cobro no duplica salida ni ticket")
    remoto={"clave":clave,"ticket":venta["ticket"],"articulos":[{"codigo":"ART001","cantidad":2}]}
    r=pedir(pos+"salida/",remoto,h)[1]
    check(r["repetido"] and stock()==inicial-2,"Repetir la solicitud remota es idempotente")
    login=pedir(api+"auth/login/",{"email":"admin@demo.pe","password":os.getenv("POS_DEMO_PASSWORD","admin12345")})[1]
    jwt={"Authorization":"Bearer "+login["access"],"X-Empresa-ID":"20987654326"}
    mov=pedir(api+"movimientos/"+r["movimiento_id"]+"/",headers=jwt)[1]
    check(mov["estado"]=="CONFIRMADO" and mov["tipo_movimiento"]=="SALIDA","Movimiento real CONFIRMADO, no modificación directa de stock")
    # Reject a sale larger than physical availability, if within POS serializer range.
    n=inicial-2+1
    if n<=9999:
        exceso={**body,"clave":str(uuid.uuid4()),"items":[{"articulo_codigo":"ART001","cantidad":n}],"recibido":str(100*n)}
        exceso.pop("total_esperado")
        caja("ventas/",exceso,esperado=(409,))
        check(stock()==inicial-2,"Stock insuficiente rechaza el cobro sin descontar unidades")
    ruta=f"ventas/{venta['id']}/anular/"
    check(caja(ruta,{"motivo":"Prueba automatizada"})[1]["estado"]=="ANULADA","Anulación registrada en POS")
    check(stock()==inicial and stock_caja()==inicial,"Reversión restaura las dos unidades en ambos sistemas")
    caja(ruta,{"motivo":"Prueba automatizada"})
    check(stock()==inicial,"Repetir anulación no devuelve unidades por segunda vez")
    reverso=pedir(pos+"reversion/",remoto,h)[1]
    check(reverso["repetido"] and stock()==inicial,"Repetir reversión remota es idempotente")
    mov=pedir(api+"movimientos/"+r["movimiento_id"]+"/",headers=jwt)[1]
    rev=pedir(api+"movimientos/"+reverso["movimiento_id"]+"/",headers=jwt)[1]
    check(mov["estado"]=="ANULADO" and rev["tipo_movimiento"]=="ENTRADA" and rev["estado"]=="CONFIRMADO","Almacén conserva salida anulada y entrada reversa confirmada")
    cierre=caja("turnos/cerrar/",{"turno":turno,"contado":"100.00"})[1]
    check(cierre["diferencia"]=="0.00","Cierre de caja sin diferencia")
    print("PRUEBA COMPLETA: integración venta/anulación verificada; stock restaurado.")


if __name__=="__main__":
    try: main()
    except (AssertionError, URLError, TimeoutError, KeyError, StopIteration) as exc:
        print(f"FALLO: {exc}. Si quedó un turno abierto, revísalo en el POS; no se borran datos automáticamente.")
        raise SystemExit(1)
