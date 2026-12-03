"""Políticas de Rentar Autos, la empresa ficticia del proyecto."""

POLITICAS: dict[str, str] = {
    "seguro": (
        "Todas las reservas incluyen seguro contra terceros y cobertura por daños al auto "
        "con una franquicia de 500.000 pesos. La cobertura no aplica si el auto se usa fuera "
        "de lo permitido en el contrato o si quien conduce no está habilitado."
    ),
    "combustible": (
        "El auto se entrega con el tanque lleno y se devuelve lleno. Si se devuelve con menos "
        "combustible, se cobra el faltante más un cargo de servicio de 15.000 pesos."
    ),
    "cancelacion": (
        "La cancelación es gratuita hasta 48 horas antes del retiro. Después se cobra un día "
        "de alquiler. Las cancelaciones las gestiona una persona del equipo, no este chat."
    ),
    "mascotas": (
        "Se aceptan mascotas en transportadora o con una funda que proteja los asientos. Si el "
        "auto se devuelve con pelos o suciedad, se cobra una limpieza de 25.000 pesos."
    ),
    "conductores": (
        "Quien conduce debe tener al menos 21 años y licencia vigente con dos años de "
        "antigüedad. Se pueden sumar conductores adicionales sin costo al momento del retiro."
    ),
    "deposito": (
        "Al retirar el auto se reserva un depósito de 300.000 pesos en una tarjeta de crédito "
        "a nombre del titular. Se libera dentro de los 7 días posteriores a la devolución."
    ),
}
