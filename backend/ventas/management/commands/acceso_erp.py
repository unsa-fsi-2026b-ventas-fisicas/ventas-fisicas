import hashlib
import secrets

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ventas.models import AccesoERP, Caja


class Command(BaseCommand):
    help = "Emite una credencial de lectura y acuse para un consumidor de eventos."

    def add_arguments(self, parser):
        parser.add_argument("--empresa", required=True)
        parser.add_argument(
            "--destino", required=True, choices=["ALMACEN", "INGRESOS", "DISTRIBUCION"]
        )
        parser.add_argument("--rotar", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        caja = (
            Caja.objects.select_for_update().filter(empresa=options["empresa"]).first()
        )
        if not caja:
            raise CommandError("Empresa inexistente.")
        destino = options["destino"]
        if (
            AccesoERP.objects.filter(caja=caja, destino=destino).exists()
            and not options["rotar"]
        ):
            raise CommandError("Ya existe una credencial. --rotar la reemplaza.")
        token = secrets.token_urlsafe(32)
        AccesoERP.objects.update_or_create(
            caja=caja,
            destino=destino,
            defaults={"huella": hashlib.sha256(token.encode()).hexdigest()},
        )
        self.stdout.write(token)
