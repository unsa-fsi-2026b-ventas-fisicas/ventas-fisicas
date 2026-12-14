import getpass
import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ventas.models import ArticuloDemo, Caja, Perfil, Venta
from ventas.stock_mock import CATALOGO


class Command(BaseCommand):
    help = "Prepara una caja y su catálogo de demostración sin restablecer ventas, claves ni existencias."

    def add_arguments(self, parser):
        parser.add_argument("--empresa", default="Local principal")
        parser.add_argument("--usuario", default="cajero")
        parser.add_argument(
            "--adoptar-historicas",
            action="store_true",
            help="Asigna a esta empresa las ventas anteriores sin empresa.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        caja, _ = Caja.objects.get_or_create(empresa=options["empresa"])
        usuario, nuevo = get_user_model().objects.get_or_create(
            username=options["usuario"]
        )
        if nuevo:
            clave = os.getenv("CAJA_PASSWORD") or getpass.getpass(
                "Contraseña del nuevo cajero: "
            )
            if len(clave) < 8:
                raise CommandError("Usa al menos ocho caracteres.")
            usuario.set_password(clave)
            usuario.save(update_fields=["password"])
        perfil, _ = Perfil.objects.get_or_create(
            usuario=usuario, defaults={"caja": caja}
        )
        if perfil.caja_id != caja.id:
            raise CommandError("El usuario ya pertenece a otra empresa.")
        for i, (nombre, familia, precio, cantidad) in enumerate(CATALOGO, start=1):
            ArticuloDemo.objects.get_or_create(
                caja=caja,
                codigo=f"ART{i:03d}",
                defaults={
                    "barras": f"2000000{i:05d}",
                    "descripcion": nombre,
                    "familia": familia,
                    "precio": precio,
                    "disponible": cantidad,
                },
            )
        if options["adoptar_historicas"]:
            Venta.objects.filter(caja__isnull=True).update(caja=caja)
        self.stdout.write(
            f"{caja.empresa} · {caja.nombre} · usuario {usuario.username}"
        )
