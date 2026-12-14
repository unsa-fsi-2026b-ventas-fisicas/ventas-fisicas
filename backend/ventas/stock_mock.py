"""Catálogo inicial del almacén de demostración y compatibilidad con el primer avance."""

CATALOGO = [
    ("Teclado", "Periféricos", "45.00", 10),
    ("Mouse", "Periféricos", "25.00", 5),
    ("Mousepad", "Accesorios", "12.50", 18),
    ("Audífonos", "Audio", "55.00", 8),
    ("Cable HDMI", "Cables", "18.00", 16),
    ("Memoria USB 32 GB", "Accesorios", "24.50", 20),
    ("Hub USB", "Accesorios", "39.90", 9),
    ("Cable USB-C", "Cables", "16.00", 14),
    ("Parlante portátil", "Audio", "69.00", 6),
    ("Webcam", "Periféricos", "85.00", 7),
    ("Adaptador de audio", "Audio", "9.90", 13),
    ("Soporte de laptop", "Accesorios", "42.00", 10),
]


class AlmacenNoDisponible(Exception):
    pass


def cantidad_simulada(disponible, modo):
    if modo == "caido":
        raise AlmacenNoDisponible("Servicio simulado de Almacén no disponible")
    return min(1, disponible) if modo == "insuficiente" else disponible


def consultar_stock(codigo, modo="normal"):
    """Consulta de la muestra inicial. El POS consulta las existencias persistidas por empresa."""
    cantidad_simulada(0, modo)
    for i, (nombre, _, _, cantidad) in enumerate(CATALOGO, start=1):
        if codigo == f"ART{i:03d}":
            return {
                "ArtCod": codigo,
                "ArtDes": nombre,
                "StkCanDis": cantidad_simulada(cantidad, modo),
            }
    return {"error": "ARTICULO_NO_ENCONTRADO", "disponible": 0}
