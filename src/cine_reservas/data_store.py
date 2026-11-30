"""Funciones de validación y persistencia usando SQLite (DER adaptado)."""

import sqlite3
from pathlib import Path
from typing import Any

MAX_FILAS = 30
MAX_ASIENTOS_POR_FILA = 30
STORE_PATH = "path"

DEFAULT_ROOM_CODE = "SALA-1"
DEFAULT_ROOM_NAME = "Sala 1 - Principal"
DEFAULT_ROWS = 5
DEFAULT_SEATS_PER_ROW = 8


def _connect(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _initialize_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS salas (
            id_sala INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo VARCHAR NOT NULL UNIQUE,
            nombre VARCHAR NOT NULL,
            habilitada BOOLEAN NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS peliculas (
            id_pelicula INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo VARCHAR NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS filas (
            id_fila INTEGER PRIMARY KEY AUTOINCREMENT,
            letra CHAR NOT NULL,
            id_sala INTEGER NOT NULL REFERENCES salas(id_sala) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS asientos (
            id_asiento INTEGER PRIMARY KEY AUTOINCREMENT,
            numero INTEGER NOT NULL,
            id_fila INTEGER NOT NULL REFERENCES filas(id_fila) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS funciones (
            id_funcion INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha DATE NOT NULL,
            hora_inicio TIME NOT NULL,
            hora_fin TIME NOT NULL,
            estado TEXT NOT NULL CHECK (estado IN ('PROGRAMADA', 'FINALIZADA', 'CANCELADA')),
            id_sala INTEGER NOT NULL REFERENCES salas(id_sala) ON DELETE CASCADE,
            id_pelicula INTEGER NOT NULL REFERENCES peliculas(id_pelicula),
            id_funcion_origen INTEGER NULL REFERENCES funciones(id_funcion)
        );
        CREATE TABLE IF NOT EXISTS funcion_asientos (
            id_funcion INTEGER NOT NULL REFERENCES funciones(id_funcion) ON DELETE CASCADE,
            id_asiento INTEGER NOT NULL REFERENCES asientos(id_asiento) ON DELETE CASCADE,
            estado TEXT NOT NULL CHECK (estado IN ('DISPONIBLE', 'OCUPADO')),
            ticket TEXT,
            PRIMARY KEY (id_funcion, id_asiento)
        );
        """
    )


def _apply_migrations(connection: sqlite3.Connection) -> None:
    version = int(connection.execute("PRAGMA user_version").fetchone()[0])
    if version < 1:
        # Una entrada por asiento: se limpian reservas previas para evitar conflictos.
        connection.execute(
            """
            UPDATE funcion_asientos
            SET estado = 'DISPONIBLE', ticket = NULL
            WHERE estado = 'OCUPADO'
            """
        )
        version = 1
    if version < 2:
        # Funciones futuras por sala: se reinicia el estado de funciones/reservas.
        connection.execute("DELETE FROM funcion_asientos")
        connection.execute("DELETE FROM funciones")
        version = 2
    connection.execute(f"PRAGMA user_version = {version}")


def _row_label(index: int) -> str:
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    if index < 26:
        return letters[index]
    return letters[index // 26 - 1] + letters[index % 26]


def _create_seating(
    connection: sqlite3.Connection, sala_id: int, filas_asientos: list[int]
) -> list[int]:
    fila_ids: list[int] = []
    for row_index, asientos in enumerate(filas_asientos):
        cursor = connection.execute(
            "INSERT INTO filas (letra, id_sala) VALUES (?, ?)",
            (_row_label(row_index), sala_id),
        )
        fila_id = int(cursor.lastrowid)
        fila_ids.append(fila_id)
        connection.executemany(
            "INSERT INTO asientos (numero, id_fila) VALUES (?, ?)",
            [(seat + 1, fila_id) for seat in range(int(asientos))],
        )
    return fila_ids


def _sync_function_seats(connection: sqlite3.Connection, function_id: int, sala_id: int) -> None:
    connection.execute(
        """
        INSERT INTO funcion_asientos (id_funcion, id_asiento, estado, ticket)
        SELECT ?, a.id_asiento, 'DISPONIBLE', NULL
        FROM asientos a
        JOIN filas f ON f.id_fila = a.id_fila
        WHERE f.id_sala = ?
          AND NOT EXISTS (
              SELECT 1 FROM funcion_asientos fa
              WHERE fa.id_funcion = ? AND fa.id_asiento = a.id_asiento
          )
        """,
        (function_id, sala_id, function_id),
    )
    # remove stale seat entries that no longer exist in sala layout
    connection.execute(
        """
        DELETE FROM funcion_asientos
        WHERE id_funcion = ?
          AND id_asiento NOT IN (
              SELECT a.id_asiento
              FROM asientos a
              JOIN filas f ON f.id_fila = a.id_fila
              WHERE f.id_sala = ?
          )
        """,
        (function_id, sala_id),
    )


def _sync_all_function_seats(connection: sqlite3.Connection, sala_id: int) -> None:
    rows = connection.execute(
        "SELECT id_funcion FROM funciones WHERE id_sala = ?",
        (sala_id,),
    ).fetchall()
    for row in rows:
        _sync_function_seats(connection, int(row["id_funcion"]), sala_id)


def _sala_row_by_codigo(connection: sqlite3.Connection, room_id: str) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT id_sala, codigo, nombre, habilitada FROM salas WHERE codigo = ?",
        (room_id,),
    ).fetchone()


def _function_view_row(connection: sqlite3.Connection, function_id: int) -> sqlite3.Row | None:
    return connection.execute(
        """
        SELECT f.id_funcion, f.fecha, f.hora_inicio, f.hora_fin, f.estado,
               f.id_sala, f.id_funcion_origen, p.titulo
        FROM funciones f
        JOIN peliculas p ON p.id_pelicula = f.id_pelicula
        WHERE f.id_funcion = ?
        """,
        (function_id,),
    ).fetchone()


def _function_dict(func: sqlite3.Row) -> dict[str, Any]:
    return {
        "id_funcion": int(func["id_funcion"]),
        "fecha": str(func["fecha"]),
        "hora_inicio": str(func["hora_inicio"]),
        "hora_fin": str(func["hora_fin"]),
        "estado": str(func["estado"]),
        "pelicula": str(func["titulo"]),
        "id_sala": int(func["id_sala"]),
        "id_funcion_origen": (
            int(func["id_funcion_origen"]) if func["id_funcion_origen"] is not None else None
        ),
    }


def _create_room(
    connection: sqlite3.Connection,
    codigo: str,
    nombre: str,
    filas_asientos: list[int],
) -> int:
    cursor = connection.execute(
        "INSERT INTO salas (codigo, nombre, habilitada) VALUES (?, ?, 1)",
        (codigo, nombre),
    )
    sala_id = int(cursor.lastrowid)
    _create_seating(connection, sala_id, filas_asientos)
    return sala_id


def _ensure_default_data(connection: sqlite3.Connection) -> None:
    count = connection.execute("SELECT COUNT(*) AS total FROM salas").fetchone()["total"]
    if int(count) == 0:
        _create_room(
            connection,
            DEFAULT_ROOM_CODE,
            DEFAULT_ROOM_NAME,
            [DEFAULT_SEATS_PER_ROW] * DEFAULT_ROWS,
        )


def create_store(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        connection = _connect(path)
        _initialize_schema(connection)
        _apply_migrations(connection)
        _ensure_default_data(connection)
        connection.commit()
        connection.close()
    except sqlite3.Error as error:
        raise ValueError(f"No se pudo cargar '{path}': {error}") from error
    return {STORE_PATH: path}


def _list_room_rows(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return connection.execute(
        "SELECT id_sala, codigo, nombre, habilitada FROM salas ORDER BY codigo"
    ).fetchall()


def _layout(connection: sqlite3.Connection, sala_id: int) -> list[dict[str, Any]]:
    filas_rows = connection.execute(
        "SELECT id_fila, letra FROM filas WHERE id_sala = ? ORDER BY id_fila",
        (sala_id,),
    ).fetchall()
    layout = []
    for row in filas_rows:
        count = connection.execute(
            "SELECT COUNT(*) AS total FROM asientos WHERE id_fila = ?",
            (int(row["id_fila"]),),
        ).fetchone()["total"]
        layout.append(
            {
                "id_fila": int(row["id_fila"]),
                "letra": str(row["letra"]),
                "asientos": int(count),
            }
        )
    return layout


def _room_view(
    connection: sqlite3.Connection, sala_row: sqlite3.Row, function_id: int | None = None
) -> dict[str, Any] | None:
    sala_id = int(sala_row["id_sala"])
    filas_config = _layout(connection, sala_id)
    has_functions = connection.execute(
        "SELECT 1 FROM funciones WHERE id_sala = ? LIMIT 1",
        (sala_id,),
    ).fetchone() is not None
    pelicula = ""
    reservas: dict[str, dict[str, str]] = {}
    function_info = None
    selected_function_id = None
    if function_id is not None:
        func = _function_view_row(connection, function_id)
        if func is not None and int(func["id_sala"]) == sala_id:
            selected_function_id = int(func["id_funcion"])
            _sync_function_seats(connection, selected_function_id, sala_id)
            pelicula = str(func["titulo"])
            function_info = _function_dict(func)
            occupied = connection.execute(
                """
                SELECT fr.orden_fila, a.numero, fa.ticket
                FROM funcion_asientos fa
                JOIN asientos a ON a.id_asiento = fa.id_asiento
                JOIN (
                    SELECT id_fila, ROW_NUMBER() OVER (ORDER BY id_fila) - 1 AS orden_fila
                    FROM filas WHERE id_sala = ?
                ) fr ON fr.id_fila = a.id_fila
                WHERE fa.id_funcion = ? AND fa.estado = 'OCUPADO'
                """,
                (sala_id, selected_function_id),
            ).fetchall()
            for row in occupied:
                position = f"{int(row['orden_fila'])}_{int(row['numero']) - 1}"
                reservas[position] = {"ticket": str(row["ticket"] or ""), "usuario": ""}

    asientos_lista = [row["asientos"] for row in filas_config]
    return {
        "id": str(sala_row["codigo"]),
        "id_sala": sala_id,
        "nombre": str(sala_row["nombre"]),
        "pelicula": pelicula,
        "habilitada": bool(sala_row["habilitada"]),
        "filas": len(filas_config),
        "asientos_por_fila": asientos_lista[0] if len(set(asientos_lista)) == 1 else None,
        "filas_config": filas_config,
        "total_asientos": sum(asientos_lista),
        "tiene_funciones": has_functions,
        "reservas": reservas,
        "funcion": function_info,
        "selected_function_id": selected_function_id,
    }


def list_rooms(store: dict[str, Any]) -> list[dict[str, Any]]:
    path = store[STORE_PATH]
    with _connect(path) as connection:
        rooms = []
        for sala_row in _list_room_rows(connection):
            view = _room_view(connection, sala_row)
            if view is not None:
                rooms.append(view)
        return rooms


def get_room(
    store: dict[str, Any], room_id: str | None, function_id: int | None = None
) -> dict[str, Any] | None:
    if room_id is None:
        return None
    path = store[STORE_PATH]
    with _connect(path) as connection:
        sala_row = _sala_row_by_codigo(connection, room_id)
        if sala_row is None:
            return None
        view = _room_view(connection, sala_row, function_id=function_id)
        connection.commit()
        return view


def _validate_function_input(funcion: dict[str, Any]) -> tuple[str, str, str, str]:
    pelicula = str(funcion.get("pelicula", "")).strip()
    if not pelicula:
        raise ValueError("La película de la función es obligatoria.")
    fecha, hora_inicio, hora_fin = _validate_schedule_input(funcion)
    return pelicula, fecha, hora_inicio, hora_fin


# Revisa que la función tenga fecha y horarios antes de guardarlos.
def _validate_schedule_input(funcion: dict[str, Any]) -> tuple[str, str, str]:
    fecha = str(funcion.get("fecha", "")).strip()
    hora_inicio = str(funcion.get("hora_inicio", "")).strip()
    hora_fin = str(funcion.get("hora_fin", "")).strip()
    if not fecha:
        raise ValueError("La fecha de la función es obligatoria.")
    if not hora_inicio:
        raise ValueError("La hora de inicio es obligatoria.")
    if not hora_fin:
        raise ValueError("La hora de fin es obligatoria.")
    return fecha, hora_inicio, hora_fin


# Lista el catálogo e indica cuántas funciones usan cada película.
def list_movies(store: dict[str, Any]) -> list[dict[str, Any]]:
    path = store[STORE_PATH]
    with _connect(path) as connection:
        rows = connection.execute(
            """
            SELECT p.id_pelicula, p.titulo, COUNT(f.id_funcion) AS funciones
            FROM peliculas p
            LEFT JOIN funciones f ON f.id_pelicula = p.id_pelicula
            GROUP BY p.id_pelicula
            ORDER BY p.titulo COLLATE NOCASE
            """
        ).fetchall()
        return [
            {
                "id_pelicula": int(row["id_pelicula"]),
                "titulo": str(row["titulo"]),
                "funciones": int(row["funciones"]),
            }
            for row in rows
        ]


# Agrega una película al catálogo sin asociarla todavía a ninguna función.
def add_movie(store: dict[str, Any], titulo: str) -> int:
    if not isinstance(titulo, str) or not titulo.strip():
        raise ValueError("El título de la película es obligatorio.")
    titulo = titulo.strip()
    path = store[STORE_PATH]
    try:
        with _connect(path) as connection:
            cursor = connection.execute("INSERT INTO peliculas (titulo) VALUES (?)", (titulo,))
            return int(cursor.lastrowid)
    except sqlite3.Error as error:
        raise OSError(f"No se pudo guardar la película en '{path}': {error}") from error


# Cambia el título solo mientras ninguna función use esa película.
def update_movie(store: dict[str, Any], movie_id: int, titulo: str) -> None:
    if not isinstance(titulo, str) or not titulo.strip():
        raise ValueError("El título de la película es obligatorio.")
    titulo = titulo.strip()
    path = store[STORE_PATH]
    try:
        with _connect(path) as connection:
            existing = connection.execute(
                "SELECT id_pelicula FROM peliculas WHERE id_pelicula = ?",
                (movie_id,),
            ).fetchone()
            if existing is None:
                raise ValueError("La película seleccionada ya no existe.")
            functions = connection.execute(
                "SELECT 1 FROM funciones WHERE id_pelicula = ? LIMIT 1",
                (movie_id,),
            ).fetchone()
            if functions:
                raise ValueError("No se puede editar una película vinculada a funciones.")
            connection.execute(
                "UPDATE peliculas SET titulo = ? WHERE id_pelicula = ?",
                (titulo, movie_id),
            )
    except sqlite3.Error as error:
        raise OSError(f"No se pudo guardar la película en '{path}': {error}") from error


# Elimina la película únicamente cuando ninguna función la tiene asignada.
def delete_movie(store: dict[str, Any], movie_id: int) -> None:
    path = store[STORE_PATH]
    try:
        with _connect(path) as connection:
            existing = connection.execute(
                "SELECT id_pelicula FROM peliculas WHERE id_pelicula = ?",
                (movie_id,),
            ).fetchone()
            if existing is None:
                raise ValueError("La película seleccionada ya no existe.")
            functions = connection.execute(
                "SELECT 1 FROM funciones WHERE id_pelicula = ? LIMIT 1",
                (movie_id,),
            ).fetchone()
            if functions:
                raise ValueError("No se puede eliminar una película vinculada a funciones.")
            connection.execute("DELETE FROM peliculas WHERE id_pelicula = ?", (movie_id,))
    except sqlite3.Error as error:
        raise OSError(f"No se pudo eliminar la película en '{path}': {error}") from error


def list_functions(store: dict[str, Any], room_id: str) -> list[dict[str, Any]]:
    path = store[STORE_PATH]
    with _connect(path) as connection:
        sala = _sala_row_by_codigo(connection, room_id)
        if sala is None:
            raise ValueError("La sala seleccionada ya no existe.")
        sala_id = int(sala["id_sala"])
        _sync_all_function_seats(connection, sala_id)
        rows = connection.execute(
            """
            SELECT f.id_funcion, f.fecha, f.hora_inicio, f.hora_fin, f.estado,
                   f.id_funcion_origen, p.titulo,
                   COALESCE(SUM(CASE WHEN fa.estado = 'OCUPADO' THEN 1 ELSE 0 END), 0) AS ocupados
            FROM funciones f
            JOIN peliculas p ON p.id_pelicula = f.id_pelicula
            LEFT JOIN funcion_asientos fa ON fa.id_funcion = f.id_funcion
            WHERE f.id_sala = ?
            GROUP BY f.id_funcion
            ORDER BY f.fecha ASC, f.hora_inicio ASC, f.id_funcion ASC
            """,
            (sala_id,),
        ).fetchall()
        connection.commit()
        return [
            {
                "id_funcion": int(row["id_funcion"]),
                "pelicula": str(row["titulo"]),
                "fecha": str(row["fecha"]),
                "hora_inicio": str(row["hora_inicio"]),
                "hora_fin": str(row["hora_fin"]),
                "estado": str(row["estado"]),
                "id_funcion_origen": (
                    int(row["id_funcion_origen"])
                    if row["id_funcion_origen"] is not None
                    else None
                ),
                "ocupados": int(row["ocupados"]),
            }
            for row in rows
        ]


def add_function(store: dict[str, Any], room_id: str, funcion: dict[str, Any]) -> int:
    path = store[STORE_PATH]
    pelicula, fecha, hora_inicio, hora_fin = _validate_function_input(funcion)
    try:
        with _connect(path) as connection:
            sala = _sala_row_by_codigo(connection, room_id)
            if sala is None:
                raise ValueError("La sala seleccionada ya no existe.")
            if not bool(sala["habilitada"]):
                raise ValueError("No se pueden crear funciones en una sala deshabilitada.")
            sala_id = int(sala["id_sala"])
            # La película debe haberse agregado al catálogo antes de programar la función.
            movie = connection.execute(
                "SELECT id_pelicula FROM peliculas WHERE titulo = ?",
                (pelicula,),
            ).fetchone()
            if movie is None:
                raise ValueError("Selecciona una película existente del catálogo.")
            pelicula_id = int(movie["id_pelicula"])
            cursor = connection.execute(
                """
                INSERT INTO funciones
                    (fecha, hora_inicio, hora_fin, estado, id_sala, id_pelicula, id_funcion_origen)
                VALUES (?, ?, ?, 'PROGRAMADA', ?, ?, NULL)
                """,
                (fecha, hora_inicio, hora_fin, sala_id, pelicula_id),
            )
            function_id = int(cursor.lastrowid)
            connection.execute(
                """
                INSERT INTO funcion_asientos (id_funcion, id_asiento, estado, ticket)
                SELECT ?, a.id_asiento, 'DISPONIBLE', NULL
                FROM asientos a
                JOIN filas f ON f.id_fila = a.id_fila
                WHERE f.id_sala = ?
                ORDER BY f.id_fila, a.numero
                """,
                (function_id, sala_id),
            )
            return function_id
    except sqlite3.Error as error:
        raise OSError(f"No se pudieron guardar los datos en '{path}': {error}") from error


# Reprograma fecha y horario sin cambiar la película asignada a la función.
def reschedule_function(
    store: dict[str, Any], function_id: int, funcion: dict[str, Any]
) -> int:
    path = store[STORE_PATH]
    fecha, hora_inicio, hora_fin = _validate_schedule_input(funcion)
    try:
        with _connect(path) as connection:
            existing = connection.execute(
                """
                SELECT f.id_funcion, f.id_sala, f.id_pelicula, f.estado, s.habilitada
                FROM funciones f
                JOIN salas s ON s.id_sala = f.id_sala
                WHERE f.id_funcion = ?
                """,
                (function_id,),
            ).fetchone()
            if existing is None:
                raise ValueError("La función seleccionada ya no existe.")
            if not bool(existing["habilitada"]):
                raise ValueError("No se puede reprogramar una función de una sala deshabilitada.")
            if str(existing["estado"]) != "PROGRAMADA":
                raise ValueError("Solo se pueden reprogramar funciones programadas.")

            sala_id = int(existing["id_sala"])
            _sync_function_seats(connection, function_id, sala_id)

            # La nueva función conserva la sala y la película de la original.
            cursor = connection.execute(
                """
                INSERT INTO funciones
                    (fecha, hora_inicio, hora_fin, estado, id_sala, id_pelicula, id_funcion_origen)
                VALUES (?, ?, ?, 'PROGRAMADA', ?, ?, ?)
                """,
                (
                    fecha,
                    hora_inicio,
                    hora_fin,
                    sala_id,
                    int(existing["id_pelicula"]),
                    function_id,
                ),
            )
            new_function_id = int(cursor.lastrowid)

            # Traslada asientos y tickets antes de cancelar y vaciar la original.
            connection.execute(
                """
                INSERT INTO funcion_asientos (id_funcion, id_asiento, estado, ticket)
                SELECT ?, id_asiento, estado, ticket
                FROM funcion_asientos
                WHERE id_funcion = ?
                """,
                (new_function_id, function_id),
            )
            connection.execute(
                "UPDATE funciones SET estado = 'CANCELADA' WHERE id_funcion = ?",
                (function_id,),
            )
            connection.execute(
                """
                UPDATE funcion_asientos
                SET estado = 'DISPONIBLE', ticket = NULL
                WHERE id_funcion = ?
                """,
                (function_id,),
            )
            return new_function_id
    except sqlite3.Error as error:
        raise OSError(f"No se pudieron guardar los datos en '{path}': {error}") from error


def delete_function(store: dict[str, Any], function_id: int) -> None:
    path = store[STORE_PATH]
    try:
        with _connect(path) as connection:
            existing = connection.execute(
                "SELECT id_funcion FROM funciones WHERE id_funcion = ?",
                (function_id,),
            ).fetchone()
            if existing is None:
                raise ValueError("La función seleccionada ya no existe.")
            replacement = connection.execute(
                "SELECT 1 FROM funciones WHERE id_funcion_origen = ? LIMIT 1",
                (function_id,),
            ).fetchone()
            if replacement:
                raise ValueError("No se puede eliminar una función que tiene una reprogramación.")
            occupied = connection.execute(
                """
                SELECT COUNT(*) AS total
                FROM funcion_asientos
                WHERE id_funcion = ? AND estado = 'OCUPADO'
                """,
                (function_id,),
            ).fetchone()["total"]
            if int(occupied) > 0:
                raise ValueError(
                    "No se puede eliminar una función que tiene reservas. "
                    "Libera o gestiona las reservas antes de continuar."
                )
            connection.execute("DELETE FROM funciones WHERE id_funcion = ?", (function_id,))
    except sqlite3.Error as error:
        raise OSError(f"No se pudieron guardar los datos en '{path}': {error}") from error


def _validate_room_input(nombre: str, filas_asientos: list[int] | None = None) -> list[int]:
    if not isinstance(nombre, str) or not nombre.strip():
        raise ValueError("El nombre de la sala es obligatorio.")
    if filas_asientos is None:
        return []
    if not isinstance(filas_asientos, list) or not filas_asientos:
        raise ValueError("La sala debe tener al menos una fila.")
    if len(filas_asientos) > MAX_FILAS:
        raise ValueError(f"'filas' debe ser un entero entre 1 y {MAX_FILAS}.")
    normalized: list[int] = []
    for seats in filas_asientos:
        if isinstance(seats, bool) or not isinstance(seats, int):
            raise ValueError(
                f"'asientos_por_fila' debe ser un entero entre 1 y {MAX_ASIENTOS_POR_FILA}."
            )
        if not 1 <= seats <= MAX_ASIENTOS_POR_FILA:
            raise ValueError(
                f"'asientos_por_fila' debe ser un entero entre 1 y {MAX_ASIENTOS_POR_FILA}."
            )
        normalized.append(seats)
    return normalized


def _normalize_layout_input(room: dict[str, Any]) -> list[int]:
    if "filas_config" in room and room["filas_config"] is not None:
        config = room["filas_config"]
        if isinstance(config, list) and config and isinstance(config[0], dict):
            return [int(item.get("asientos", 0)) for item in config]
        if isinstance(config, list):
            return [int(item) for item in config]
    filas = room.get("filas")
    asientos = room.get("asientos_por_fila")
    if isinstance(asientos, list):
        return [int(value) for value in asientos]
    if filas is not None and asientos is not None:
        return [int(asientos)] * int(filas)
    return []


def add_room(store: dict[str, Any], room: dict[str, Any]) -> None:
    codigo = str(room.get("id", "")).strip()
    nombre = str(room.get("nombre", "")).strip()
    path = store[STORE_PATH]
    try:
        if not codigo:
            raise ValueError("El código de la sala es obligatorio.")
        filas_asientos = _validate_room_input(nombre, _normalize_layout_input(room))
        with _connect(path) as connection:
            existing = connection.execute(
                "SELECT 1 FROM salas WHERE codigo = ?", (codigo,)
            ).fetchone()
            if existing:
                raise ValueError(f"El ID de sala '{codigo}' está duplicado.")
            _create_room(connection, codigo, nombre, filas_asientos)
    except ValueError as error:
        raise OSError(f"No se pudieron guardar los datos en '{path}': {error}") from error
    except sqlite3.Error as error:
        raise OSError(f"No se pudieron guardar los datos en '{path}': {error}") from error


# Elimina la sala solo si todavía no tiene funciones asociadas.
def delete_room(store: dict[str, Any], room_id: str) -> None:
    path = store[STORE_PATH]
    try:
        with _connect(path) as connection:
            sala = _sala_row_by_codigo(connection, room_id)
            if sala is None:
                raise ValueError("La sala seleccionada ya no existe.")
            has_functions = connection.execute(
                "SELECT 1 FROM funciones WHERE id_sala = ? LIMIT 1",
                (int(sala["id_sala"]),),
            ).fetchone()
            if has_functions:
                raise ValueError("No se puede eliminar una sala que ya tiene funciones creadas.")
            connection.execute("DELETE FROM salas WHERE id_sala = ?", (int(sala["id_sala"]),))
    except sqlite3.Error as error:
        raise OSError(f"No se pudieron guardar los datos en '{path}': {error}") from error


def _asiento_id_for_position(
    connection: sqlite3.Connection, sala_id: int, position: str
) -> int | None:
    parts = position.split("_")
    if len(parts) != 2 or not all(part.isdigit() for part in parts):
        return None
    row_index, seat_index = (int(parts[0]), int(parts[1]))
    filas_rows = connection.execute(
        "SELECT id_fila FROM filas WHERE id_sala = ? ORDER BY id_fila",
        (sala_id,),
    ).fetchall()
    if row_index < 0 or row_index >= len(filas_rows):
        return None
    fila_id = int(filas_rows[row_index]["id_fila"])
    seat_row = connection.execute(
        "SELECT id_asiento FROM asientos WHERE id_fila = ? AND numero = ?",
        (fila_id, seat_index + 1),
    ).fetchone()
    return int(seat_row["id_asiento"]) if seat_row else None


def _get_function_in_room(
    connection: sqlite3.Connection, room_id: str, function_id: int | None
) -> tuple[int, int]:
    sala = _sala_row_by_codigo(connection, room_id)
    if sala is None:
        raise ValueError("La sala seleccionada ya no existe.")
    sala_id = int(sala["id_sala"])
    if function_id is None:
        raise ValueError("Selecciona una función para continuar.")
    func = connection.execute(
        "SELECT id_funcion, id_sala FROM funciones WHERE id_funcion = ?",
        (function_id,),
    ).fetchone()
    if func is None or int(func["id_sala"]) != sala_id:
        raise ValueError("La función seleccionada no existe en esta sala.")
    _sync_function_seats(connection, int(func["id_funcion"]), sala_id)
    return sala_id, int(func["id_funcion"])


# Impide nuevas reservas si la sala está deshabilitada, sin bloquear liberaciones.
def _ensure_room_enabled(connection: sqlite3.Connection, sala_id: int) -> None:
    sala = connection.execute(
        "SELECT habilitada FROM salas WHERE id_sala = ?",
        (sala_id,),
    ).fetchone()
    if sala is None:
        raise ValueError("La sala seleccionada ya no existe.")
    if not bool(sala["habilitada"]):
        raise ValueError("No se pueden crear reservas en una sala deshabilitada.")


# Evita nuevas reservas en funciones que ya fueron canceladas o finalizadas.
def _ensure_function_is_programmed(connection: sqlite3.Connection, function_id: int) -> None:
    row = connection.execute(
        "SELECT estado FROM funciones WHERE id_funcion = ?",
        (function_id,),
    ).fetchone()
    if row is None:
        raise ValueError("La función seleccionada ya no existe.")
    if str(row["estado"]) != "PROGRAMADA":
        raise ValueError("No se pueden crear reservas en una función cancelada o finalizada.")


def update_room(store: dict[str, Any], room_id: str, changes: dict[str, Any]) -> None:
    path = store[STORE_PATH]
    try:
        with _connect(path) as connection:
            sala = _sala_row_by_codigo(connection, room_id)
            if sala is None:
                raise ValueError("La sala seleccionada ya no existe.")
            sala_id = int(sala["id_sala"])
            current_layout = _layout(connection, sala_id)
            current_by_id = {row["id_fila"]: row for row in current_layout}

            nombre = str(changes.get("nombre", sala["nombre"])).strip()
            habilitada = changes.get("habilitada", bool(sala["habilitada"]))
            if not isinstance(habilitada, bool):
                raise ValueError("El estado de la sala no es válido.")

            if "filas_config" in changes and changes["filas_config"] is not None:
                raw_specs = changes["filas_config"]
            elif "asientos_por_fila" in changes or "filas" in changes:
                counts = _normalize_layout_input(changes)
                raw_specs = []
                for index, count in enumerate(counts):
                    fila_id = (
                        current_layout[index]["id_fila"] if index < len(current_layout) else None
                    )
                    raw_specs.append({"id_fila": fila_id, "asientos": count})
            else:
                raw_specs = [
                    {"id_fila": row["id_fila"], "asientos": row["asientos"]}
                    for row in current_layout
                ]

            if not isinstance(raw_specs, list) or not raw_specs:
                raise ValueError("La sala debe tener al menos una fila.")
            if len(raw_specs) > MAX_FILAS:
                raise ValueError(f"'filas' debe ser un entero entre 1 y {MAX_FILAS}.")

            target_specs: list[dict[str, int | None]] = []
            seen_ids: set[int] = set()
            for spec in raw_specs:
                if not isinstance(spec, dict):
                    raise ValueError("La configuración de filas no es válida.")
                raw_id = spec.get("id_fila")
                fila_id = int(raw_id) if raw_id is not None else None
                asientos = spec.get("asientos")
                if isinstance(asientos, bool) or not isinstance(asientos, int):
                    raise ValueError(
                        f"'asientos_por_fila' debe ser un entero entre 1 y {MAX_ASIENTOS_POR_FILA}."
                    )
                if not 1 <= asientos <= MAX_ASIENTOS_POR_FILA:
                    raise ValueError(
                        f"'asientos_por_fila' debe ser un entero entre 1 y {MAX_ASIENTOS_POR_FILA}."
                    )
                if fila_id is not None:
                    if fila_id not in current_by_id:
                        raise ValueError("La fila seleccionada no existe en la sala.")
                    if fila_id in seen_ids:
                        raise ValueError("La configuración de filas no es válida.")
                    seen_ids.add(fila_id)
                target_specs.append({"id_fila": fila_id, "asientos": asientos})

            _validate_room_input(nombre, [int(s["asientos"]) for s in target_specs])

            target_ids = {
                int(spec["id_fila"]) for spec in target_specs if spec["id_fila"] is not None
            }
            # La distribución es compartida, así que queda fija desde la primera función.
            layout_changed = len(target_specs) != len(current_layout) or any(
                spec["id_fila"] != row["id_fila"]
                or int(spec["asientos"]) != int(row["asientos"])
                for spec, row in zip(target_specs, current_layout)
            )
            has_functions = connection.execute(
                "SELECT 1 FROM funciones WHERE id_sala = ? LIMIT 1",
                (sala_id,),
            ).fetchone() is not None
            if has_functions and layout_changed:
                raise ValueError(
                    "No se puede modificar la distribución de asientos de una sala "
                    "que ya tiene funciones creadas. Elimina las funciones antes de continuar."
                )

            # Block removing rows that have occupied seats in any function of the sala.
            for row in current_layout:
                if row["id_fila"] in target_ids:
                    continue
                occupied = connection.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM funcion_asientos fa
                    JOIN asientos a ON a.id_asiento = fa.id_asiento
                    JOIN funciones f ON f.id_funcion = fa.id_funcion
                    WHERE f.id_sala = ? AND fa.estado = 'OCUPADO' AND a.id_fila = ?
                    """,
                    (sala_id, int(row["id_fila"])),
                ).fetchone()["total"]
                if int(occupied) > 0:
                    raise ValueError(
                        "No se puede quitar una fila que tiene asientos reservados "
                        "en alguna función. Libera esas reservas antes de continuar."
                    )

            # Block reducing seats in a row when affected seats are occupied in any function.
            for spec in target_specs:
                fila_id = spec["id_fila"]
                if fila_id is None:
                    continue
                new_count = int(spec["asientos"])
                current_count = int(current_by_id[int(fila_id)]["asientos"])
                if new_count < current_count:
                    occupied = connection.execute(
                        """
                        SELECT COUNT(*) AS total
                        FROM funcion_asientos fa
                        JOIN asientos a ON a.id_asiento = fa.id_asiento
                        JOIN funciones f ON f.id_funcion = fa.id_funcion
                        WHERE f.id_sala = ? AND fa.estado = 'OCUPADO'
                          AND a.id_fila = ? AND a.numero > ?
                        """,
                        (sala_id, int(fila_id), new_count),
                    ).fetchone()["total"]
                    if int(occupied) > 0:
                        raise ValueError(
                            "No se puede reducir la cantidad de asientos porque hay "
                            "reservas en los asientos que quedarían fuera en alguna función. "
                            "Libera esas reservas antes de continuar."
                        )

            connection.execute(
                "UPDATE salas SET nombre = ?, habilitada = ? WHERE id_sala = ?",
                (nombre, int(habilitada), sala_id),
            )

            # Remove rows not present in target.
            for row in current_layout:
                if row["id_fila"] not in target_ids:
                    connection.execute(
                        "DELETE FROM filas WHERE id_fila = ?",
                        (int(row["id_fila"]),),
                    )

            # Apply target layout in order.
            for index, spec in enumerate(target_specs):
                fila_id = spec["id_fila"]
                new_count = int(spec["asientos"])
                letra = _row_label(index)
                if fila_id is None:
                    cursor = connection.execute(
                        "INSERT INTO filas (letra, id_sala) VALUES (?, ?)",
                        (letra, sala_id),
                    )
                    fila_id = int(cursor.lastrowid)
                    connection.executemany(
                        "INSERT INTO asientos (numero, id_fila) VALUES (?, ?)",
                        [(seat + 1, fila_id) for seat in range(new_count)],
                    )
                else:
                    fila_id = int(fila_id)
                    connection.execute(
                        "UPDATE filas SET letra = ? WHERE id_fila = ?",
                        (letra, fila_id),
                    )
                    current_count = int(current_by_id[fila_id]["asientos"])
                    if new_count > current_count:
                        connection.executemany(
                            "INSERT INTO asientos (numero, id_fila) VALUES (?, ?)",
                            [(seat + 1, fila_id) for seat in range(current_count, new_count)],
                        )
                    elif new_count < current_count:
                        connection.execute(
                            "DELETE FROM asientos WHERE id_fila = ? AND numero > ?",
                            (fila_id, new_count),
                        )

            _sync_all_function_seats(connection, sala_id)
    except sqlite3.Error as error:
        raise OSError(f"No se pudieron guardar los datos en '{path}': {error}") from error


def set_reservation(
    store: dict[str, Any],
    room_id: str,
    function_id: int | None,
    position: str,
    reservation: dict[str, str] | None,
) -> None:
    path = store[STORE_PATH]
    try:
        with _connect(path) as connection:
            sala_id, fid = _get_function_in_room(connection, room_id, function_id)
            if reservation is not None:
                _ensure_room_enabled(connection, sala_id)
                _ensure_function_is_programmed(connection, fid)
            asiento_id = _asiento_id_for_position(connection, sala_id, position)
            if asiento_id is None:
                raise ValueError(f"La reserva '{position}' está fuera de los límites de la sala.")
            if reservation is None:
                connection.execute(
                    """
                    UPDATE funcion_asientos
                    SET estado = 'DISPONIBLE', ticket = NULL
                    WHERE id_funcion = ? AND id_asiento = ?
                    """,
                    (fid, asiento_id),
                )
            else:
                ticket = str(reservation.get("ticket", "")).strip()
                if not ticket:
                    raise ValueError(f"La reserva '{position}' no tiene un ticket válido.")
                duplicate = connection.execute(
                    """
                    SELECT 1
                    FROM funcion_asientos
                    WHERE id_funcion = ? AND estado = 'OCUPADO' AND ticket = ? AND id_asiento != ?
                    """,
                    (fid, ticket, asiento_id),
                ).fetchone()
                if duplicate is not None:
                    raise ValueError(
                        f"El número de entrada '{ticket}' ya está asignado "
                        "a otro asiento de la función."
                    )
                connection.execute(
                    """
                    UPDATE funcion_asientos
                    SET estado = 'OCUPADO', ticket = ?
                    WHERE id_funcion = ? AND id_asiento = ?
                    """,
                    (ticket, fid, asiento_id),
                )
    except sqlite3.Error as error:
        raise OSError(f"No se pudieron guardar los datos en '{path}': {error}") from error


def set_reservations(
    store: dict[str, Any],
    room_id: str,
    function_id: int | None,
    reservations: dict[str, dict[str, str]],
) -> None:
    path = store[STORE_PATH]
    try:
        with _connect(path) as connection:
            sala_id, fid = _get_function_in_room(connection, room_id, function_id)
            if reservations:
                _ensure_room_enabled(connection, sala_id)
                _ensure_function_is_programmed(connection, fid)

            resolved = []
            for position, reservation in reservations.items():
                asiento_id = _asiento_id_for_position(connection, sala_id, position)
                if asiento_id is None:
                    raise ValueError(
                        f"La reserva '{position}' está fuera de los límites de la sala."
                    )
                ticket = str(reservation.get("ticket", "")).strip()
                if not ticket:
                    raise ValueError(f"La reserva '{position}' no tiene un ticket válido.")
                resolved.append((position, asiento_id, ticket))

            tickets = [ticket for _, _, ticket in resolved]
            if len(set(tickets)) != len(tickets):
                raise ValueError("Cada asiento debe tener un número de entrada distinto.")

            for position, asiento_id, ticket in resolved:
                row = connection.execute(
                    "SELECT estado FROM funcion_asientos WHERE id_funcion = ? AND id_asiento = ?",
                    (fid, asiento_id),
                ).fetchone()
                if row is not None and row["estado"] == "OCUPADO":
                    raise ValueError(f"El asiento '{position}' ya está reservado.")
                duplicate = connection.execute(
                    """
                    SELECT 1
                    FROM funcion_asientos
                    WHERE id_funcion = ? AND estado = 'OCUPADO' AND ticket = ?
                    """,
                    (fid, ticket),
                ).fetchone()
                if duplicate is not None:
                    raise ValueError(
                        f"El número de entrada '{ticket}' ya está asignado "
                        "a otro asiento de la función."
                    )

            for _, asiento_id, ticket in resolved:
                connection.execute(
                    """
                    UPDATE funcion_asientos
                    SET estado = 'OCUPADO', ticket = ?
                    WHERE id_funcion = ? AND id_asiento = ?
                    """,
                    (ticket, fid, asiento_id),
                )
    except sqlite3.Error as error:
        raise OSError(f"No se pudieron guardar los datos en '{path}': {error}") from error


def clear_room_reservations(store: dict[str, Any], room_id: str, function_id: int | None) -> int:
    path = store[STORE_PATH]
    try:
        with _connect(path) as connection:
            _, fid = _get_function_in_room(connection, room_id, function_id)
            count_row = connection.execute(
                """
                SELECT COUNT(*) AS total
                FROM funcion_asientos
                WHERE id_funcion = ? AND estado = 'OCUPADO'
                """,
                (fid,),
            ).fetchone()
            cleared = int(count_row["total"]) if count_row else 0
            connection.execute(
                """
                UPDATE funcion_asientos
                SET estado = 'DISPONIBLE', ticket = NULL
                WHERE id_funcion = ? AND estado = 'OCUPADO'
                """,
                (fid,),
            )
            return cleared
    except sqlite3.Error as error:
        raise OSError(f"No se pudieron guardar los datos en '{path}': {error}") from error
