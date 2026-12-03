"""Entidades del sistema de reservas."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

Categoria = Literal["economico", "compacto", "suv"]
EstadoReserva = Literal["proxima", "en_curso", "terminada"]
CATEGORIAS: tuple[Categoria, ...] = ("economico", "compacto", "suv")


@dataclass(frozen=True)
class Cliente:
    cliente_id: str
    nombre: str
    situacion: str


@dataclass(frozen=True)
class Auto:
    auto_id: str
    modelo: str
    categoria: Categoria
    patente: str


@dataclass(frozen=True)
class Tarifa:
    categoria: Categoria
    precio_diario: int
    seguro_diario: int
    impuestos_porcentaje: int


@dataclass(frozen=True)
class Reserva:
    codigo: str
    cliente_id: str
    auto_id: str
    modelo: str
    categoria: Categoria
    retiro: date
    sucursal_retiro: str
    devolucion: date
    sucursal_devolucion: str
    total: int
    pagado: int
    # Fecha de devolución con la que se hizo la reserva. El tope de extensión se mide
    # contra esta fecha y no contra la vigente, así varios cambios no lo superan.
    devolucion_original: date | None = None

    @property
    def tope_extension_desde(self) -> date:
        return self.devolucion_original or self.devolucion

    @property
    def saldo(self) -> int:
        return self.total - self.pagado

    def estado(self, hoy: date) -> EstadoReserva:
        if hoy < self.retiro:
            return "proxima"
        if hoy <= self.devolucion:
            return "en_curso"
        return "terminada"


@dataclass(frozen=True)
class Propuesta:
    propuesta_id: str
    codigo: str
    devolucion_actual: date
    nueva_devolucion: date
    total_actual: int
    nuevo_total: int
    nuevo_saldo: int
    creada: datetime
    vence: datetime
    usada: bool

    @property
    def diferencia(self) -> int:
        return self.nuevo_total - self.total_actual
