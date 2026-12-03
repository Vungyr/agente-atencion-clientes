"""Atomicidad de las transacciones de la base de reservas."""

import sqlite3

import pytest

from reservas.base import BaseReservas
from reservas.modelos import Cliente


def cantidad_de_clientes(base: BaseReservas) -> int:
    with base.transaccion() as con:
        fila = con.execute("SELECT COUNT(*) FROM clientes").fetchone()
    return int(fila[0])


def test_un_error_deshace_todo_el_bloque(base: BaseReservas) -> None:
    antes = cantidad_de_clientes(base)
    with pytest.raises(RuntimeError), base.transaccion() as con:
        con.execute("INSERT INTO clientes VALUES ('x1', 'X', 'x')")
        raise RuntimeError
    assert cantidad_de_clientes(base) == antes


def test_una_transaccion_anidada_no_confirma_antes_que_la_externa(base: BaseReservas) -> None:
    antes = cantidad_de_clientes(base)
    with pytest.raises(RuntimeError), base.transaccion() as con:
        con.execute("INSERT INTO clientes VALUES ('x1', 'X', 'x')")
        base.agregar_cliente(Cliente("x2", "Y", "y"))
        raise RuntimeError
    assert cantidad_de_clientes(base) == antes


def test_el_esquema_rechaza_reservas_inconsistentes(base: BaseReservas) -> None:
    with pytest.raises(sqlite3.IntegrityError), base.transaccion() as con:
        con.execute(
            "INSERT INTO reservas VALUES "
            "('R-X', 'nadie', 'E1', '2027-03-10', 'A', '2027-03-12', 'A', '2027-03-12', 10, 0)"
        )
    with pytest.raises(sqlite3.IntegrityError), base.transaccion() as con:
        con.execute(
            "INSERT INTO reservas VALUES "
            "('R-Y', 'ana', 'E1', '2027-03-10', 'A', '2027-03-10', 'A', '2027-03-10', 10, 0)"
        )
