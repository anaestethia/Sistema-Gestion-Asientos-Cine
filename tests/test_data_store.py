import ast
from pathlib import Path

import pytest

from cine_reservas.data_store import (
    add_function,
    add_room,
    clear_room_reservations,
    create_store,
    delete_function,
    get_room,
    list_functions,
    list_rooms,
    set_reservation,
    set_reservations,
    update_function,
    update_room,
)


def test_application_modules_do_not_define_classes():
    package = Path(__file__).parents[1] / "src" / "cine_reservas"
    modules = (package / "app.py", package / "data_store.py")

    for module in modules:
        tree = ast.parse(module.read_text(encoding="utf-8"))
        assert not any(isinstance(node, ast.ClassDef) for node in ast.walk(tree)), module.name


def test_creates_default_data_without_functions_when_database_is_missing(tmp_path):
    path = tmp_path / "cine_data.db"

    store = create_store(path)

    assert path.exists()
    rooms = list_rooms(store)
    assert rooms[0]["id"] == "SALA-1"
    assert rooms[0]["nombre"] == "Sala 1 - Principal"
    assert rooms[0]["filas"] == 5
    assert rooms[0]["asientos_por_fila"] == 8
    assert rooms[0]["total_asientos"] == 40
    assert list_functions(store, "SALA-1") == []
    room = get_room(store, "SALA-1")
    assert room["reservas"] == {}
    assert room["funcion"] is None


def test_function_crud_and_room_without_fixed_movie(tmp_path):
    store = create_store(tmp_path / "cine_data.db")

    add_room(
        store,
        {
            "id": "SALA-2",
            "nombre": "Sala 2",
            "filas": 4,
            "asientos_por_fila": 6,
        },
    )
    update_room(store, "SALA-2", {"nombre": "Sala Dos", "filas": 4, "asientos_por_fila": 6})
    assert get_room(store, "SALA-2")["nombre"] == "Sala Dos"

    fid = add_function(
        store,
        "SALA-2",
        {
            "pelicula": "Dune",
            "fecha": "2026-11-12",
            "hora_inicio": "16:00",
            "hora_fin": "18:30",
        },
    )
    functions = list_functions(store, "SALA-2")
    assert len(functions) == 1
    assert functions[0]["id_funcion"] == fid
    assert functions[0]["pelicula"] == "Dune"
    assert functions[0]["ocupados"] == 0

    room = get_room(store, "SALA-2", fid)
    assert room["pelicula"] == "Dune"
    assert room["funcion"]["fecha"] == "2026-11-12"
    assert room["reservas"] == {}

    update_function(
        store,
        fid,
        {
            "pelicula": "Dune: Parte Dos",
            "fecha": "2026-11-12",
            "hora_inicio": "19:00",
            "hora_fin": "21:30",
        },
    )
    assert get_room(store, "SALA-2", fid)["pelicula"] == "Dune: Parte Dos"

    delete_function(store, fid)
    assert list_functions(store, "SALA-2") == []
    assert get_room(store, "SALA-2", fid)["funcion"] is None


def test_reservations_are_per_function_and_survive_reload(tmp_path):
    path = tmp_path / "cine_data.db"
    store = create_store(path)

    add_room(store, {"id": "SALA-2", "nombre": "Sala 2", "filas": 3, "asientos_por_fila": 4})
    f1 = add_function(
        store,
        "SALA-2",
        {"pelicula": "A", "fecha": "2026-11-12", "hora_inicio": "16:00", "hora_fin": "18:00"},
    )
    f2 = add_function(
        store,
        "SALA-2",
        {"pelicula": "B", "fecha": "2026-11-12", "hora_inicio": "20:00", "hora_fin": "22:00"},
    )

    set_reservation(store, "SALA-2", f1, "1_1", {"ticket": "T-100", "usuario": ""})
    set_reservation(store, "SALA-2", f2, "1_1", {"ticket": "T-200", "usuario": ""})

    loaded = create_store(path)
    assert get_room(loaded, "SALA-2", f1)["reservas"]["1_1"]["ticket"] == "T-100"
    assert get_room(loaded, "SALA-2", f2)["reservas"]["1_1"]["ticket"] == "T-200"

    set_reservation(loaded, "SALA-2", f1, "1_1", None)
    assert get_room(create_store(path), "SALA-2", f1)["reservas"] == {}
    assert get_room(create_store(path), "SALA-2", f2)["reservas"]["1_1"]["ticket"] == "T-200"


def test_multiple_reservations_unique_tickets_and_occupied_preserved(tmp_path):
    store = create_store(tmp_path / "cine_data.db")
    add_room(store, {"id": "SALA-3", "nombre": "Sala 3", "filas": 2, "asientos_por_fila": 3})
    fid = add_function(
        store,
        "SALA-3",
        {"pelicula": "Film", "fecha": "2026-11-12", "hora_inicio": "16:00", "hora_fin": "18:00"},
    )

    set_reservations(
        store,
        "SALA-3",
        fid,
        {
            "0_0": {"ticket": "T-1001", "usuario": ""},
            "0_1": {"ticket": "T-1002", "usuario": ""},
        },
    )

    with pytest.raises(ValueError, match="ya está reservado"):
        set_reservations(
            store,
            "SALA-3",
            fid,
            {
                "0_1": {"ticket": "T-2002", "usuario": ""},
                "0_2": {"ticket": "T-2003", "usuario": ""},
            },
        )

    reservations = get_room(store, "SALA-3", fid)["reservas"]
    assert reservations["0_0"]["ticket"] == "T-1001"
    assert reservations["0_1"]["ticket"] == "T-1002"
    assert "0_2" not in reservations


def test_rejects_duplicate_ticket_numbers_per_function(tmp_path):
    store = create_store(tmp_path / "cine_data.db")
    add_room(store, {"id": "SALA-3", "nombre": "Sala 3", "filas": 2, "asientos_por_fila": 3})
    fid = add_function(
        store,
        "SALA-3",
        {"pelicula": "Film", "fecha": "2026-11-12", "hora_inicio": "16:00", "hora_fin": "18:00"},
    )

    with pytest.raises(ValueError, match="número de entrada distinto"):
        set_reservations(
            store,
            "SALA-3",
            fid,
            {
                "0_0": {"ticket": "T-3000", "usuario": ""},
                "0_1": {"ticket": "T-3000", "usuario": ""},
            },
        )

    set_reservation(store, "SALA-3", fid, "0_0", {"ticket": "T-3001", "usuario": ""})

    with pytest.raises(ValueError, match="ya está asignado"):
        set_reservation(store, "SALA-3", fid, "0_1", {"ticket": "T-3001", "usuario": ""})

    assert get_room(store, "SALA-3", fid)["reservas"]["0_0"]["ticket"] == "T-3001"
    assert "0_1" not in get_room(store, "SALA-3", fid)["reservas"]


def test_cannot_delete_function_with_reservations(tmp_path):
    store = create_store(tmp_path / "cine_data.db")
    add_room(store, {"id": "SALA-4", "nombre": "Sala 4", "filas": 2, "asientos_por_fila": 2})
    fid = add_function(
        store,
        "SALA-4",
        {"pelicula": "Film", "fecha": "2026-11-12", "hora_inicio": "16:00", "hora_fin": "18:00"},
    )
    set_reservation(store, "SALA-4", fid, "0_0", {"ticket": "T-1", "usuario": ""})

    with pytest.raises(ValueError, match="reservas"):
        delete_function(store, fid)

    assert len(list_functions(store, "SALA-4")) == 1


def test_rejects_malformed_database(tmp_path):
    path = tmp_path / "cine_data.db"
    path.write_text("esto no es sqlite", encoding="utf-8")

    with pytest.raises(ValueError, match="No se pudo cargar"):
        create_store(path)


@pytest.mark.parametrize(
    "room",
    [
        {"id": "SALA-1", "nombre": "Duplicada", "filas": 2, "asientos_por_fila": 2},
        {"id": "SALA-2", "nombre": "Invalida", "filas": 31, "asientos_por_fila": 2},
    ],
)
def test_rejects_invalid_rooms(tmp_path, room):
    store = create_store(tmp_path / "cine_data.db")

    with pytest.raises(OSError):
        add_room(store, room)

    assert len(list_rooms(store)) == 1


def test_rejects_reservations_outside_room_dimensions(tmp_path):
    store = create_store(tmp_path / "cine_data.db")
    add_room(store, {"id": "SALA-2", "nombre": "Sala 2", "filas": 2, "asientos_por_fila": 2})
    fid = add_function(
        store,
        "SALA-2",
        {"pelicula": "Film", "fecha": "2026-11-12", "hora_inicio": "16:00", "hora_fin": "18:00"},
    )

    with pytest.raises(ValueError, match="fuera de los límites"):
        set_reservation(store, "SALA-2", fid, "99_0", {"ticket": "T-1", "usuario": ""})


def test_database_applies_normalized_schema(tmp_path):
    import sqlite3

    path = tmp_path / "cine_data.db"
    create_store(path)

    with sqlite3.connect(path) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert {
            "salas",
            "peliculas",
            "filas",
            "asientos",
            "funciones",
            "funcion_asientos",
        }.issubset(tables)
        assert connection.execute("SELECT COUNT(*) FROM filas").fetchone()[0] == 5
        assert connection.execute("SELECT COUNT(*) FROM asientos").fetchone()[0] == 40
        # no functions created by default; data is not preserved across model migration intent
        assert connection.execute("SELECT COUNT(*) FROM funciones").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM funcion_asientos").fetchone()[0] == 0
        sala = connection.execute("SELECT codigo, nombre, habilitada FROM salas").fetchone()
        assert sala[0] == "SALA-1"
        assert sala[1] == "Sala 1 - Principal"
        assert sala[2] == 1


def test_variable_row_layout_shared_across_functions_and_blocks_affected_reservations(tmp_path):
    store = create_store(tmp_path / "cine_data.db")
    add_room(
        store,
        {
            "id": "SALA-VAR",
            "nombre": "Sala Variable",
            "filas_config": [3, 3, 3, 5, 5, 5, 5],
        },
    )
    f1 = add_function(
        store,
        "SALA-VAR",
        {"pelicula": "Dune", "fecha": "2026-11-12", "hora_inicio": "16:00", "hora_fin": "18:00"},
    )
    f2 = add_function(
        store,
        "SALA-VAR",
        {"pelicula": "Alien", "fecha": "2026-11-12", "hora_inicio": "20:00", "hora_fin": "22:00"},
    )

    room = get_room(store, "SALA-VAR", f1)
    assert room["filas"] == 7
    assert room["total_asientos"] == 29
    assert [row["asientos"] for row in room["filas_config"]] == [3, 3, 3, 5, 5, 5, 5]

    # reservation in one function blocks layout changes that affect that seat for the whole room
    set_reservation(store, "SALA-VAR", f1, "3_4", {"ticket": "TICK-201", "usuario": ""})

    layout = get_room(store, "SALA-VAR")["filas_config"]
    with pytest.raises(ValueError, match="reservas"):
        update_room(
            store,
            "SALA-VAR",
            {
                "nombre": "Sala Variable",
                "filas_config": [
                    {"id_fila": layout[0]["id_fila"], "asientos": 3},
                    {"id_fila": layout[1]["id_fila"], "asientos": 3},
                    {"id_fila": layout[2]["id_fila"], "asientos": 3},
                    {"id_fila": layout[3]["id_fila"], "asientos": 4},  # would remove occupied 3_4
                    {"id_fila": layout[4]["id_fila"], "asientos": 5},
                    {"id_fila": layout[5]["id_fila"], "asientos": 5},
                    {"id_fila": layout[6]["id_fila"], "asientos": 5},
                ],
            },
        )

    # unaffected changes apply to room and are visible in all functions
    set_reservation(store, "SALA-VAR", f2, "1_2", {"ticket": "TICK-200", "usuario": ""})
    layout = get_room(store, "SALA-VAR")["filas_config"]
    update_room(
        store,
        "SALA-VAR",
        {
            "nombre": "Sala Variable",
            "filas_config": [
                {"id_fila": layout[0]["id_fila"], "asientos": 4},
                {"id_fila": layout[1]["id_fila"], "asientos": 3},
                {"id_fila": layout[2]["id_fila"], "asientos": 3},
                {"id_fila": layout[3]["id_fila"], "asientos": 5},
                {"id_fila": layout[4]["id_fila"], "asientos": 6},
                {"id_fila": layout[5]["id_fila"], "asientos": 5},
                {"id_fila": None, "asientos": 2},
            ],
        },
    )

    r1 = get_room(store, "SALA-VAR", f1)
    r2 = get_room(store, "SALA-VAR", f2)
    assert [row["asientos"] for row in r1["filas_config"]] == [4, 3, 3, 5, 6, 5, 2]
    assert r1["filas_config"] == r2["filas_config"]
    assert r1["reservas"]["3_4"]["ticket"] == "TICK-201"
    assert r2["reservas"]["1_2"]["ticket"] == "TICK-200"


def test_clear_room_reservations_frees_only_selected_function(tmp_path):
    store = create_store(tmp_path / "cine_data.db")
    add_room(store, {"id": "SALA-5", "nombre": "Sala 5", "filas": 2, "asientos_por_fila": 3})
    f1 = add_function(
        store,
        "SALA-5",
        {"pelicula": "A", "fecha": "2026-11-12", "hora_inicio": "16:00", "hora_fin": "18:00"},
    )
    f2 = add_function(
        store,
        "SALA-5",
        {"pelicula": "B", "fecha": "2026-11-12", "hora_inicio": "20:00", "hora_fin": "22:00"},
    )

    set_reservation(store, "SALA-5", f1, "0_0", {"ticket": "TICK-1", "usuario": ""})
    set_reservation(store, "SALA-5", f1, "1_2", {"ticket": "TICK-2", "usuario": ""})
    set_reservation(store, "SALA-5", f2, "0_0", {"ticket": "TICK-3", "usuario": ""})

    cleared = clear_room_reservations(store, "SALA-5", f1)

    assert cleared == 2
    assert get_room(store, "SALA-5", f1)["reservas"] == {}
    assert get_room(store, "SALA-5", f2)["reservas"]["0_0"]["ticket"] == "TICK-3"
    assert clear_room_reservations(store, "SALA-5", f1) == 0
