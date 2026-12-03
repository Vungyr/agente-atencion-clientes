"""Base SQLite del sistema de reservas.

La base vive en memoria y se carga desde cero en cada arranque, porque solo
guarda datos de prueba. Un candado serializa el acceso entre hilos.
"""

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime

from reservas.modelos import Auto, Categoria, Cliente, Propuesta, Reserva, Tarifa

ESQUEMA = """
CREATE TABLE clientes (
    cliente_id TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    situacion TEXT NOT NULL
);
CREATE TABLE autos (
    auto_id TEXT PRIMARY KEY,
    modelo TEXT NOT NULL,
    categoria TEXT NOT NULL,
    patente TEXT NOT NULL
);
CREATE TABLE tarifas (
    categoria TEXT PRIMARY KEY,
    precio_diario INTEGER NOT NULL,
    seguro_diario INTEGER NOT NULL,
    impuestos_porcentaje INTEGER NOT NULL
);
CREATE TABLE reservas (
    codigo TEXT PRIMARY KEY,
    cliente_id TEXT NOT NULL REFERENCES clientes (cliente_id),
    auto_id TEXT NOT NULL REFERENCES autos (auto_id),
    retiro TEXT NOT NULL,
    sucursal_retiro TEXT NOT NULL,
    devolucion TEXT NOT NULL,
    sucursal_devolucion TEXT NOT NULL,
    devolucion_original TEXT NOT NULL,
    total INTEGER NOT NULL CHECK (total >= 0),
    pagado INTEGER NOT NULL CHECK (pagado >= 0),
    CHECK (devolucion > retiro)
);
CREATE TABLE propuestas (
    propuesta_id TEXT PRIMARY KEY,
    codigo TEXT NOT NULL REFERENCES reservas (codigo),
    devolucion_actual TEXT NOT NULL,
    nueva_devolucion TEXT NOT NULL,
    total_actual INTEGER NOT NULL,
    nuevo_total INTEGER NOT NULL CHECK (nuevo_total >= 0),
    nuevo_saldo INTEGER NOT NULL,
    creada TEXT NOT NULL,
    vence TEXT NOT NULL,
    usada INTEGER NOT NULL DEFAULT 0 CHECK (usada IN (0, 1))
);
CREATE TABLE cambios (
    cambio_id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL REFERENCES reservas (codigo),
    dia TEXT NOT NULL,
    momento TEXT NOT NULL
);
"""

CONSULTA_RESERVAS = """
SELECT r.codigo, r.cliente_id, r.auto_id, a.modelo, a.categoria, r.retiro,
       r.sucursal_retiro, r.devolucion, r.sucursal_devolucion, r.devolucion_original,
       r.total, r.pagado
FROM reservas r JOIN autos a ON a.auto_id = r.auto_id
"""


def _a_reserva(fila: sqlite3.Row) -> Reserva:
    return Reserva(
        codigo=fila["codigo"],
        cliente_id=fila["cliente_id"],
        auto_id=fila["auto_id"],
        modelo=fila["modelo"],
        categoria=fila["categoria"],
        retiro=date.fromisoformat(fila["retiro"]),
        sucursal_retiro=fila["sucursal_retiro"],
        devolucion=date.fromisoformat(fila["devolucion"]),
        sucursal_devolucion=fila["sucursal_devolucion"],
        total=fila["total"],
        pagado=fila["pagado"],
        devolucion_original=date.fromisoformat(fila["devolucion_original"]),
    )


class BaseReservas:
    def __init__(self) -> None:
        self._conexion = sqlite3.connect(":memory:", check_same_thread=False)
        self._conexion.row_factory = sqlite3.Row
        self._candado = threading.RLock()
        self._profundidad = 0
        self._conexion.execute("PRAGMA foreign_keys = ON")
        self._conexion.executescript(ESQUEMA)

    @contextmanager
    def transaccion(self) -> Iterator[sqlite3.Connection]:
        """Ejecuta un bloque de forma atómica: confirma todo o no cambia nada.

        Si se abre una transacción dentro de otra, la interna se suma a la
        externa: solo la externa confirma o deshace.
        """
        with self._candado:
            if self._profundidad:
                self._profundidad += 1
                try:
                    yield self._conexion
                finally:
                    self._profundidad -= 1
                return
            self._profundidad = 1
            try:
                with self._conexion:
                    yield self._conexion
            finally:
                self._profundidad = 0

    def agregar_cliente(self, cliente: Cliente) -> None:
        with self.transaccion() as con:
            con.execute(
                "INSERT INTO clientes VALUES (?, ?, ?)",
                (cliente.cliente_id, cliente.nombre, cliente.situacion),
            )

    def agregar_auto(self, auto: Auto) -> None:
        with self.transaccion() as con:
            con.execute(
                "INSERT INTO autos VALUES (?, ?, ?, ?)",
                (auto.auto_id, auto.modelo, auto.categoria, auto.patente),
            )

    def guardar_tarifa(self, tarifa: Tarifa) -> None:
        with self.transaccion() as con:
            con.execute(
                "INSERT OR REPLACE INTO tarifas VALUES (?, ?, ?, ?)",
                (
                    tarifa.categoria,
                    tarifa.precio_diario,
                    tarifa.seguro_diario,
                    tarifa.impuestos_porcentaje,
                ),
            )

    def agregar_reserva(self, reserva: Reserva) -> None:
        with self.transaccion() as con:
            con.execute(
                "INSERT INTO reservas VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    reserva.codigo,
                    reserva.cliente_id,
                    reserva.auto_id,
                    reserva.retiro.isoformat(),
                    reserva.sucursal_retiro,
                    reserva.devolucion.isoformat(),
                    reserva.sucursal_devolucion,
                    reserva.tope_extension_desde.isoformat(),
                    reserva.total,
                    reserva.pagado,
                ),
            )

    def tarifa(self, categoria: Categoria) -> Tarifa:
        with self._candado:
            fila = self._conexion.execute(
                "SELECT * FROM tarifas WHERE categoria = ?", (categoria,)
            ).fetchone()
        if fila is None:
            raise KeyError(categoria)
        return Tarifa(
            categoria=fila["categoria"],
            precio_diario=fila["precio_diario"],
            seguro_diario=fila["seguro_diario"],
            impuestos_porcentaje=fila["impuestos_porcentaje"],
        )

    def listar_reservas(self, cliente_id: str) -> list[Reserva]:
        """Reservas del cliente, de la más próxima a la más lejana."""
        with self._candado:
            filas = self._conexion.execute(
                CONSULTA_RESERVAS + " WHERE r.cliente_id = ? ORDER BY r.retiro",
                (cliente_id,),
            ).fetchall()
        return [_a_reserva(f) for f in filas]

    def obtener_reserva(self, cliente_id: str, codigo: str) -> Reserva | None:
        """La reserva solo se devuelve si pertenece al cliente indicado."""
        with self._candado:
            fila = self._conexion.execute(
                CONSULTA_RESERVAS + " WHERE r.cliente_id = ? AND r.codigo = ?",
                (cliente_id, codigo),
            ).fetchone()
        return None if fila is None else _a_reserva(fila)

    def autos_disponibles(
        self,
        categoria: Categoria,
        desde: date,
        hasta: date,
        excluir_codigo: str | None = None,
    ) -> list[Auto]:
        """Autos de la categoría sin reservas que se superpongan con [desde, hasta).

        Un auto devuelto un día puede retirarse ese mismo día.
        """
        with self._candado:
            filas = self._conexion.execute(
                """
                SELECT a.* FROM autos a
                WHERE a.categoria = ?
                  AND NOT EXISTS (
                    SELECT 1 FROM reservas r
                    WHERE r.auto_id = a.auto_id
                      AND r.retiro < ? AND r.devolucion > ?
                      AND r.codigo IS NOT ?
                  )
                ORDER BY a.auto_id
                """,
                (categoria, hasta.isoformat(), desde.isoformat(), excluir_codigo),
            ).fetchall()
        return [
            Auto(
                auto_id=f["auto_id"],
                modelo=f["modelo"],
                categoria=f["categoria"],
                patente=f["patente"],
            )
            for f in filas
        ]

    def guardar_propuesta(self, propuesta: Propuesta) -> None:
        with self.transaccion() as con:
            con.execute(
                "INSERT INTO propuestas VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    propuesta.propuesta_id,
                    propuesta.codigo,
                    propuesta.devolucion_actual.isoformat(),
                    propuesta.nueva_devolucion.isoformat(),
                    propuesta.total_actual,
                    propuesta.nuevo_total,
                    propuesta.nuevo_saldo,
                    propuesta.creada.isoformat(),
                    propuesta.vence.isoformat(),
                    int(propuesta.usada),
                ),
            )

    def registrar_cambio(self, codigo: str, momento: datetime) -> None:
        """Anota un cambio aplicado. `dia` es la fecha local del momento del cambio."""
        with self.transaccion() as con:
            con.execute(
                "INSERT INTO cambios (codigo, dia, momento) VALUES (?, ?, ?)",
                (codigo, momento.date().isoformat(), momento.isoformat()),
            )

    def cambios_del_dia(self, codigo: str, dia: date) -> int:
        with self._candado:
            fila = self._conexion.execute(
                "SELECT COUNT(*) FROM cambios WHERE codigo = ? AND dia = ?",
                (codigo, dia.isoformat()),
            ).fetchone()
        return int(fila[0])

    def obtener_propuesta(self, cliente_id: str, propuesta_id: str) -> Propuesta | None:
        """La propuesta solo se devuelve si su reserva pertenece al cliente indicado."""
        with self._candado:
            fila = self._conexion.execute(
                """
                SELECT p.* FROM propuestas p JOIN reservas r ON r.codigo = p.codigo
                WHERE p.propuesta_id = ? AND r.cliente_id = ?
                """,
                (propuesta_id, cliente_id),
            ).fetchone()
        if fila is None:
            return None
        return Propuesta(
            propuesta_id=fila["propuesta_id"],
            codigo=fila["codigo"],
            devolucion_actual=date.fromisoformat(fila["devolucion_actual"]),
            nueva_devolucion=date.fromisoformat(fila["nueva_devolucion"]),
            total_actual=fila["total_actual"],
            nuevo_total=fila["nuevo_total"],
            nuevo_saldo=fila["nuevo_saldo"],
            creada=datetime.fromisoformat(fila["creada"]),
            vence=datetime.fromisoformat(fila["vence"]),
            usada=bool(fila["usada"]),
        )

    def marcar_propuesta_usada(self, propuesta_id: str) -> None:
        with self.transaccion() as con:
            con.execute("UPDATE propuestas SET usada = 1 WHERE propuesta_id = ?", (propuesta_id,))

    def actualizar_devolucion(self, codigo: str, devolucion: date, total: int) -> None:
        with self.transaccion() as con:
            con.execute(
                "UPDATE reservas SET devolucion = ?, total = ? WHERE codigo = ?",
                (devolucion.isoformat(), total, codigo),
            )
