import ast
from pathlib import Path

import pytest

from cine_reservas.data_store import (
    add_function,
    add_movie,
    add_room,
    clear_room_reservations,
    create_store,
    delete_function,
    delete_movie,
    delete_room,
    get_room,
    list_functions,
    list_movies,
    list_rooms,
    reschedule_function,
    set_reservation,
    set_reservations,
    update_movie,
    update_room,
)


def _create_function(store, room_id, function):
    movie_titles = {movie["titulo"] for movie in list_movies(store)}
    if function["pelicula"] not in movie_titles:
        add_movie(store, function["pelicula"])
    return add_function(store, room_id, function)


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

    fid = _create_function(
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
    set_reservation(store, "SALA-2", fid, "0_0", {"ticket": "T-REPROGRAMAR", "usuario": ""})

    new_fid = reschedule_function(
        store,
        fid,
        {
            "fecha": "2026-11-12",
            "hora_inicio": "19:00",
            "hora_fin": "21:30",
            "pelicula": "No debería cambiar",
        },
    )
    original = get_room(store, "SALA-2", fid)
    reprogrammed = get_room(store, "SALA-2", new_fid)
    assert original["funcion"]["estado"] == "CANCELADA"
    assert original["reservas"] == {}
    assert reprogrammed["funcion"]["estado"] == "PROGRAMADA"
    assert reprogrammed["funcion"]["id_funcion_origen"] == fid
    assert reprogrammed["pelicula"] == "Dune"
    assert reprogrammed["funcion"]["fecha"] == "2026-11-12"
    assert reprogrammed["funcion"]["hora_inicio"] == "19:00"
    assert reprogrammed["funcion"]["hora_fin"] == "21:30"
    assert reprogrammed["reservas"]["0_0"]["ticket"] == "T-REPROGRAMAR"
    with pytest.raises(ValueError, match="función cancelada"):
        set_reservation(store, "SALA-2", fid, "0_1", {"ticket": "T-OTRO", "usuario": ""})

    functions = list_functions(store, "SALA-2")
    assert len(functions) == 2
    assert next(f for f in functions if f["id_funcion"] == fid)["estado"] == "CANCELADA"
    assert next(f for f in functions if f["id_funcion"] == new_fid)["id_funcion_origen"] == fid

    with pytest.raises(ValueError, match="reprogramación"):
        delete_function(store, fid)
    with pytest.raises(ValueError, match="programadas"):
        reschedule_function(
            store,
            fid,
            {"fecha": "2026-11-14", "hora_inicio": "20:00", "hora_fin": "22:00"},
        )

    set_reservation(store, "SALA-2", new_fid, "0_0", None)
    delete_function(store, new_fid)
    delete_function(store, fid)
    assert list_functions(store, "SALA-2") == []
    assert get_room(store, "SALA-2", new_fid)["funcion"] is None


def test_add_function_requires_a_movie_from_the_catalog(tmp_path):
    store = create_store(tmp_path / "cine_data.db")
    add_room(store, {"id": "SALA-2", "nombre": "Sala 2", "filas": 2, "asientos_por_fila": 3})

    with pytest.raises(ValueError, match="catálogo"):
        add_function(
            store,
            "SALA-2",
            {
                "pelicula": "Desconocida",
                "fecha": "2026-11-12",
                "hora_inicio": "16:00",
                "hora_fin": "18:00",
            },
        )
    assert list_movies(store) == []


def test_movie_management_blocks_changes_while_any_function_uses_it(tmp_path):
    store = create_store(tmp_path / "cine_data.db")
    movie_id = add_movie(store, "Dune")
    assert list_movies(store) == [{"id_pelicula": movie_id, "titulo": "Dune", "funciones": 0}]
    update_movie(store, movie_id, "Dune: Parte Uno")
    assert list_movies(store)[0]["titulo"] == "Dune: Parte Uno"

    add_room(store, {"id": "SALA-2", "nombre": "Sala 2", "filas": 2, "asientos_por_fila": 3})
    add_room(store, {"id": "SALA-3", "nombre": "Sala 3", "filas": 2, "asientos_por_fila": 3})
    first = _create_function(
        store,
        "SALA-2",
        {
            "pelicula": "Dune: Parte Uno",
            "fecha": "2026-11-12",
            "hora_inicio": "16:00",
            "hora_fin": "18:00",
        },
    )
    second = _create_function(
        store,
        "SALA-3",
        {
            "pelicula": "Dune: Parte Uno",
            "fecha": "2026-11-13",
            "hora_inicio": "16:00",
            "hora_fin": "18:00",
        },
    )

    assert list_movies(store)[0]["funciones"] == 2
    with pytest.raises(ValueError, match="vinculada a funciones"):
        update_movie(store, movie_id, "Otro título")
    with pytest.raises(ValueError, match="vinculada a funciones"):
        delete_movie(store, movie_id)

    delete_function(store, first)
    delete_function(store, second)
    update_movie(store, movie_id, "Otro título")
    delete_movie(store, movie_id)
    assert list_movies(store) == []


def test_room_can_only_be_deleted_when_it_has_no_functions(tmp_path):
    store = create_store(tmp_path / "cine_data.db")
    add_room(store, {"id": "SALA-2", "nombre": "Sala 2", "filas": 2, "asientos_por_fila": 3})

    delete_room(store, "SALA-2")
    assert get_room(store, "SALA-2") is None

    add_room(store, {"id": "SALA-3", "nombre": "Sala 3", "filas": 2, "asientos_por_fila": 3})
    _create_function(
        store,
        "SALA-3",
        {"pelicula": "Film", "fecha": "2026-11-12", "hora_inicio": "16:00", "hora_fin": "18:00"},
    )
    with pytest.raises(ValueError, match="funciones creadas"):
        delete_room(store, "SALA-3")
    assert get_room(store, "SALA-3") is not None


def test_disabled_room_keeps_existing_data_but_rejects_new_functions_and_reservations(tmp_path):
    store = create_store(tmp_path / "cine_data.db")
    add_room(store, {"id": "SALA-2", "nombre": "Sala 2", "filas": 2, "asientos_por_fila": 3})
    function_id = _create_function(
        store,
        "SALA-2",
        {"pelicula": "Film", "fecha": "2026-11-12", "hora_inicio": "16:00", "hora_fin": "18:00"},
    )
    set_reservation(store, "SALA-2", function_id, "0_0", {"ticket": "T-1", "usuario": ""})

    update_room(store, "SALA-2", {"habilitada": False})

    room = get_room(store, "SALA-2", function_id)
    assert room["habilitada"] is False
    assert room["reservas"]["0_0"]["ticket"] == "T-1"
    assert len(list_functions(store, "SALA-2")) == 1
    with pytest.raises(ValueError, match="deshabilitada"):
        add_function(
            store,
            "SALA-2",
            {
                "pelicula": "Another Film",
                "fecha": "2026-11-13",
                "hora_inicio": "19:00",
                "hora_fin": "21:00",
            },
        )
    with pytest.raises(ValueError, match="deshabilitada"):
        set_reservation(store, "SALA-2", function_id, "0_1", {"ticket": "T-2", "usuario": ""})
    with pytest.raises(ValueError, match="deshabilitada"):
        set_reservations(
            store,
            "SALA-2",
            function_id,
            {"0_1": {"ticket": "T-2", "usuario": ""}},
        )

    set_reservation(store, "SALA-2", function_id, "0_0", None)
    assert get_room(store, "SALA-2", function_id)["reservas"] == {}

    update_room(store, "SALA-2", {"habilitada": True})
    assert get_room(store, "SALA-2")["habilitada"] is True
    set_reservation(store, "SALA-2", function_id, "0_1", {"ticket": "T-3", "usuario": ""})


def test_reservations_are_per_function_and_survive_reload(tmp_path):
    path = tmp_path / "cine_data.db"
    store = create_store(path)

    add_room(store, {"id": "SALA-2", "nombre": "Sala 2", "filas": 3, "asientos_por_fila": 4})
    f1 = _create_function(
        store,
        "SALA-2",
        {"pelicula": "A", "fecha": "2026-11-12", "hora_inicio": "16:00", "hora_fin": "18:00"},
    )
    f2 = _create_function(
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
    fid = _create_function(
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
    fid = _create_function(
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
    fid = _create_function(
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
    fid = _create_function(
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


def test_room_layout_can_be_changed_before_functions_are_created(tmp_path):
    store = create_store(tmp_path / "cine_data.db")
    add_room(
        store,
        {
            "id": "SALA-VAR",
            "nombre": "Sala Variable",
            "filas_config": [3, 3],
        },
    )
    room = get_room(store, "SALA-VAR")
    assert room["tiene_funciones"] is False

    update_room(
        store,
        "SALA-VAR",
        {
            "nombre": "Sala Variable",
            "filas_config": [
                {"id_fila": room["filas_config"][0]["id_fila"], "asientos": 4},
                {"id_fila": room["filas_config"][1]["id_fila"], "asientos": 3},
                {"id_fila": None, "asientos": 2},
            ],
        },
    )

    updated = get_room(store, "SALA-VAR")
    assert [row["asientos"] for row in updated["filas_config"]] == [4, 3, 2]


@pytest.mark.parametrize("change", ["add_seat", "remove_seat", "add_row", "remove_row"])
def test_room_layout_is_locked_after_functions_are_created(tmp_path, change):
    store = create_store(tmp_path / "cine_data.db")
    add_room(store, {"id": "SALA-VAR", "nombre": "Sala Variable", "filas_config": [3, 3]})
    f1 = _create_function(
        store,
        "SALA-VAR",
        {"pelicula": "Dune", "fecha": "2026-11-12", "hora_inicio": "16:00", "hora_fin": "18:00"},
    )
    f2 = _create_function(
        store,
        "SALA-VAR",
        {"pelicula": "Alien", "fecha": "2026-11-12", "hora_inicio": "20:00", "hora_fin": "22:00"},
    )
    set_reservation(store, "SALA-VAR", f1, "0_0", {"ticket": "TICK-201", "usuario": ""})
    set_reservation(store, "SALA-VAR", f2, "1_2", {"ticket": "TICK-200", "usuario": ""})

    room = get_room(store, "SALA-VAR", f1)
    assert room["tiene_funciones"] is True
    layout = room["filas_config"]
    specs = [
        {"id_fila": row["id_fila"], "asientos": row["asientos"]}
        for row in layout
    ]
    if change == "add_seat":
        specs[0]["asientos"] += 1
    elif change == "remove_seat":
        specs[0]["asientos"] -= 1
    elif change == "add_row":
        specs.append({"id_fila": None, "asientos": 2})
    else:
        specs.pop()

    with pytest.raises(ValueError, match="funciones creadas"):
        update_room(store, "SALA-VAR", {"nombre": "Sala Variable", "filas_config": specs})

    update_room(store, "SALA-VAR", {"nombre": "Sala Renombrada"})
    first = get_room(store, "SALA-VAR", f1)
    second = get_room(store, "SALA-VAR", f2)
    assert first["nombre"] == "Sala Renombrada"
    assert first["filas_config"] == layout == second["filas_config"]
    assert first["reservas"]["0_0"]["ticket"] == "TICK-201"
    assert second["reservas"]["1_2"]["ticket"] == "TICK-200"


def test_clear_room_reservations_frees_only_selected_function(tmp_path):
    store = create_store(tmp_path / "cine_data.db")
    add_room(store, {"id": "SALA-5", "nombre": "Sala 5", "filas": 2, "asientos_por_fila": 3})
    f1 = _create_function(
        store,
        "SALA-5",
        {"pelicula": "A", "fecha": "2026-11-12", "hora_inicio": "16:00", "hora_fin": "18:00"},
    )
    f2 = _create_function(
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
