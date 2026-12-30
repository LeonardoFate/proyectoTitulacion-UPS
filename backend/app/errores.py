class ErrorNegocio(Exception):
    """Error de regla de negocio; main.py lo convierte en una respuesta HTTP."""

    def __init__(self, status_code: int, detalle: str) -> None:
        super().__init__(detalle)
        self.status_code = status_code
        self.detalle = detalle
