from django.core.management.base import BaseCommand, CommandError
from rest_framework.exceptions import APIException
from ventas.caja import confirmar_almacen, confirmar_anulacion_almacen
from ventas.models import Venta


class Command(BaseCommand):
    help = "Reintenta operaciones POS persistidas cuyo resultado de Almacén quedó pendiente."

    def handle(self, *args, **kwargs):
        pendientes = list(Venta.objects.filter(almacen_integrado=True, estado="PENDIENTE").order_by("id").values_list("pk", flat=True))
        anulaciones = list(Venta.objects.filter(almacen_anulacion_pendiente=True).order_by("id").values_list("pk", flat=True))
        errores = 0
        for funcion, ids in [(confirmar_almacen, pendientes), (confirmar_anulacion_almacen, anulaciones)]:
            for pk in ids:
                try:
                    venta = funcion(pk)
                    self.stdout.write(f"{venta.ticket}: {venta.estado}")
                except APIException as exc:
                    errores += 1
                    self.stderr.write(f"Venta {pk}: {exc.detail}")
        if errores:
            raise CommandError(f"{errores} operaciones requieren revisión; no se emitieron tickets nuevos por ellas.")
        self.stdout.write(f"Revisadas: {len(pendientes)+len(anulaciones)} operaciones.")
