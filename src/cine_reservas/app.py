import re
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

from .data_store import (
    MAX_ASIENTOS_POR_FILA,
    MAX_FILAS,
    add_function,
    add_movie,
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
from .data_store import (
    add_room as save_room,
)


# Pasa el número de fila a letra, siguiendo con AA después de la Z.
def row_letter(index: int) -> str:
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    if index < 26:
        return letters[index]
    return letters[index // 26 - 1] + letters[index % 26]


# Arma la etiqueta visible de un asiento, por ejemplo A1.
def seat_label(row_index: int, seat_index: int) -> str:
    return f"{row_letter(row_index)}{seat_index + 1}"


# Busca la sala activa con la función indicada o la que está seleccionada.
def get_room_view(app, function_id=None):
    if not app.get("active_room_id"):
        return None
    fid = app.get("active_function_id") if function_id is None else function_id
    return get_room(app["store"], app["active_room_id"], fid)


# Devuelve la función asociada a la sala que se está mostrando.
def get_selected_function(app, room=None):
    room = room or get_room_view(app)
    if not room:
        return None
    return room.get("funcion")


# Resume fecha, horario, película y estado para mostrar la función.
def format_function_label(funcion):
    if not funcion:
        return "Sin función seleccionada"
    return (
        f"{funcion.get('fecha', '')} {funcion.get('hora_inicio', '')}-{funcion.get('hora_fin', '')}"
        f" · {funcion.get('pelicula', '')} ({funcion.get('estado', '')})"
    )


# Prepara una versión corta de la función para mensajes y confirmaciones.
def function_display_text(funcion):
    if not funcion:
        return "Sin función seleccionada"
    return (
        f"{funcion.get('pelicula', '')} · {funcion.get('fecha', '')} "
        f"{funcion.get('hora_inicio', '')}-{funcion.get('hora_fin', '')}"
    )

COLORS = {
    "background": "#111116",
    "surface": "#18181f",
    "surface_alt": "#202029",
    "border": "#2b2b36",
    "text": "#f4f3fa",
    "muted": "#92919f",
    "purple": "#7d70e8",
    "purple_light": "#a59bff",
    "green": "#15d6a0",
    "green_dark": "#123a32",
    "red": "#fa3f72",
    "red_dark": "#461c2b",
    "blue": "#4c8dff",
    "blue_dark": "#203b68",
}
FREE_COLOR = "#123a32"
OCCUPIED_COLOR = "#461c2b"
SELECTED_COLOR = "#203b68"


# Prepara el estado inicial, carga los datos y arma la ventana principal.
def create_app(root, data_path=None):
    app = {"root": root, "closed": False}
    root.title("CineManager | Operaciones de cine")
    root.geometry("1440x900")
    root.minsize(1080, 700)
    root.configure(background=COLORS["background"])
    if data_path:
        app["data_path"] = Path(data_path)
    else:
        app_directory = (
            Path(sys.executable).resolve().parent
            if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parents[2]
        )
        app["data_path"] = app_directory / "cine_data.db"
    try:
        app["store"] = create_store(app["data_path"])
    except (OSError, ValueError) as error:
        messagebox.showerror("Error de datos", str(error), parent=root)
        app["closed"] = True
        root.destroy()
        return app
    rooms = list_rooms(app["store"])
    app["active_room_id"] = rooms[0]["id"] if rooms else None
    app["active_function_id"] = None
    app["room_ids_by_label"] = {}
    app["selected_seats"] = set()
    app["current_view"] = "asientos"
    app["activity_entries"] = []
    configure_styles(app)
    build_ui(app)
    refresh_rooms(app)
    return app


# Define los colores y estilos comunes de los controles de la interfaz.
def configure_styles(app):
    style = ttk.Style(app["root"])
    style.theme_use("clam")
    style.configure(
        "Dark.TCombobox",
        fieldbackground=COLORS["surface_alt"],
        background=COLORS["surface_alt"],
        foreground=COLORS["text"],
        arrowcolor=COLORS["muted"],
        bordercolor=COLORS["border"],
        lightcolor=COLORS["border"],
        darkcolor=COLORS["border"],
        padding=8,
    )
    style.configure("TFrame", background=COLORS["surface"])
    style.configure(
        "TLabel", background=COLORS["surface"], foreground=COLORS["text"], font=("Segoe UI", 9)
    )
    style.configure(
        "TEntry",
        fieldbackground=COLORS["surface_alt"],
        foreground=COLORS["text"],
        insertcolor=COLORS["text"],
        bordercolor=COLORS["border"],
        lightcolor=COLORS["border"],
        darkcolor=COLORS["border"],
        padding=7,
    )
    style.configure(
        "TButton",
        background=COLORS["surface_alt"],
        foreground=COLORS["text"],
        bordercolor=COLORS["border"],
        padding=(12, 7),
        font=("Segoe UI", 9),
    )
    style.map("TButton", background=[("active", "#30303c")], foreground=[("disabled", "#686875")])
    style.configure("TSeparator", background=COLORS["border"])
    style.configure("TLabelframe", background=COLORS["surface"])
    style.configure("TLabelframe.Label", background=COLORS["surface"], foreground=COLORS["muted"])
    style.map(
        "Dark.TCombobox",
        fieldbackground=[("readonly", COLORS["surface_alt"])],
        foreground=[("readonly", COLORS["text"])],
        selectbackground=[("readonly", COLORS["surface_alt"])],
        selectforeground=[("readonly", COLORS["text"])],
    )
    style.configure(
        "Dark.Treeview",
        background=COLORS["surface"],
        fieldbackground=COLORS["surface"],
        foreground=COLORS["text"],
        borderwidth=0,
        rowheight=36,
        font=("Segoe UI", 10),
    )
    style.configure(
        "Dark.Treeview.Heading",
        background=COLORS["surface_alt"],
        foreground=COLORS["muted"],
        borderwidth=0,
        font=("Segoe UI", 9, "bold"),
        padding=(10, 9),
    )
    style.map(
        "Dark.Treeview",
        background=[("selected", "#302b55")],
        foreground=[("selected", COLORS["text"])],
    )
    style.configure(
        "Dark.Vertical.TScrollbar",
        background=COLORS["surface_alt"],
        troughcolor=COLORS["background"],
        bordercolor=COLORS["background"],
        arrowcolor=COLORS["muted"],
    )
    style.configure(
        "Dark.Horizontal.TScrollbar",
        background=COLORS["surface_alt"],
        troughcolor=COLORS["background"],
        bordercolor=COLORS["background"],
        arrowcolor=COLORS["muted"],
    )


# Crea una etiqueta con la tipografía y los colores que usa la aplicación.
def label(app, parent, text="", *, size=10, color=None, bold=False, **kwargs):
    return tk.Label(
        parent,
        text=text,
        bg=kwargs.pop("bg", COLORS["surface"]),
        fg=color or COLORS["text"],
        font=("Segoe UI", size, "bold" if bold else "normal"),
        **kwargs,
    )


# Crea un botón con el aspecto correspondiente a su importancia o acción.
def button(app, parent, text, command, *, primary=False, danger=False, compact=False):
    if primary:
        background, foreground = (COLORS["purple"], "white")
        active = COLORS["purple_light"]
    elif danger:
        background, foreground = (COLORS["red"], "white")
        active = "#ff6289"
    else:
        background, foreground = (COLORS["surface_alt"], COLORS["text"])
        active = "#30303c"
    return tk.Button(
        parent,
        text=text,
        command=command,
        background=background,
        foreground=foreground,
        activebackground=active,
        activeforeground=foreground,
        disabledforeground="#686875",
        relief="flat",
        borderwidth=0,
        padx=12 if compact else 16,
        pady=7 if compact else 10,
        font=("Segoe UI", 9, "bold"),
        cursor="hand2",
    )


# Monta la cabecera, navegación, vistas y pie de la ventana.
def build_ui(app):
    app["root"].columnconfigure(0, weight=1)
    app["root"].rowconfigure(0, weight=1)
    app["root"].rowconfigure(0, weight=0)
    app["root"].rowconfigure(1, weight=1)
    app["root"].rowconfigure(2, weight=0)
    app["root"].columnconfigure(0, weight=1)
    app["header"] = tk.Frame(
        app["root"],
        bg=COLORS["background"],
        padx=22,
        pady=12,
        highlightbackground=COLORS["border"],
        highlightthickness=1,
    )
    app["header"].grid(row=0, column=0, sticky="ew")
    app["header"].columnconfigure(1, weight=1)
    brand = tk.Frame(app["header"], bg=COLORS["background"])
    brand.grid(row=0, column=0, sticky="w")
    tk.Label(
        brand,
        text="C",
        bg=COLORS["purple"],
        fg="white",
        font=("Segoe UI", 12, "bold"),
        width=2,
        height=1,
        pady=5,
    ).pack(side="left", padx=(0, 9))
    label(app, brand, "CineManager", size=12, bold=True, bg=COLORS["background"]).pack(side="left")
    label(
        app,
        brand,
        "  ·  CENTRO DE OPERACIONES",
        size=8,
        color=COLORS["muted"],
        bg=COLORS["background"],
    ).pack(side="left")
    navigation = tk.Frame(app["header"], bg=COLORS["background"])
    navigation.grid(row=0, column=1)
    app["nav_buttons"] = {}
    for key, title in (
        ("asientos", "Asientos"),
        ("reservas", "Reservas"),
        ("funciones", "Funciones"),
        ("actividad", "Actividad"),
    ):
        button = tk.Button(
            navigation,
            text=title,
            command=lambda selected=key: show_view(app, selected),
            bg=COLORS["background"],
            fg=COLORS["muted"],
            activebackground=COLORS["background"],
            activeforeground=COLORS["text"],
            relief="flat",
            borderwidth=0,
            padx=16,
            pady=9,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        button.pack(side="left", padx=3)
        app["nav_buttons"][key] = button
    status = tk.Frame(app["header"], bg=COLORS["background"])
    status.grid(row=0, column=2, sticky="e")
    label(
        app, status, "●  Sistema activo", size=8, color=COLORS["green"], bg=COLORS["background"]
    ).pack(side="left", padx=(0, 12))
    tk.Label(
        status,
        text="AM",
        bg=COLORS["surface_alt"],
        fg=COLORS["text"],
        font=("Segoe UI", 8, "bold"),
        width=3,
        pady=5,
    ).pack(side="left")
    app["content"] = tk.Frame(app["root"], bg=COLORS["background"], padx=18, pady=16)
    app["content"].grid(row=1, column=0, sticky="nsew")
    app["content"].columnconfigure(0, weight=0, minsize=310)
    app["content"].columnconfigure(1, weight=1)
    app["content"].rowconfigure(0, weight=1)
    build_room_overview(app)
    build_seat_view(app)
    build_reservations_view(app)
    build_functions_view(app)
    build_activity_view(app)
    app["footer"] = tk.Frame(
        app["root"],
        bg=COLORS["background"],
        padx=18,
        pady=9,
        highlightbackground=COLORS["border"],
        highlightthickness=1,
    )
    app["footer"].grid(row=2, column=0, sticky="ew")
    label(
        app,
        app["footer"],
        "●  Cambios guardados automáticamente",
        size=8,
        color=COLORS["green"],
        bg=COLORS["background"],
    ).pack(side="left")
    app["footer_time"] = label(
        app, app["footer"], "", size=8, color=COLORS["muted"], bg=COLORS["background"]
    )
    app["footer_time"].pack(side="right")
    show_view(app, "asientos")


# Devuelve un panel con el fondo y borde que comparten las tarjetas.
def card_panel(app, parent, *, padding=14):
    return tk.Frame(
        parent,
        bg=COLORS["surface"],
        padx=padding,
        pady=padding,
        highlightbackground=COLORS["border"],
        highlightthickness=1,
    )


# Arma el resumen lateral de sala, película, capacidad y disponibilidad.
def build_room_overview(app):
    app["overview"] = card_panel(app, app["content"], padding=14)
    app["overview"].grid(row=0, column=0, sticky="nsew", padx=(0, 14))
    app["overview"].columnconfigure(0, weight=1)
    app["overview"].rowconfigure(13, weight=1)
    heading = tk.Frame(app["overview"], bg=COLORS["surface"])
    heading.grid(row=0, column=0, sticky="ew")
    label(app, heading, "Resumen de sala", size=12, bold=True).pack(side="left")
    app["room_count_label"] = label(app, heading, "", size=8, color=COLORS["muted"])
    app["room_count_label"].pack(side="right")
    label(app, app["overview"], "SALA ACTUAL", size=8, color=COLORS["muted"]).grid(
        row=1, column=0, sticky="w", pady=(18, 6)
    )
    app["room_combo"] = ttk.Combobox(
        app["overview"], state="readonly", style="Dark.TCombobox", font=("Segoe UI", 9)
    )
    app["room_combo"].grid(row=2, column=0, sticky="ew")
    app["room_combo"].bind("<<ComboboxSelected>>", lambda *_args: on_room_selected(app, *_args))
    app["poster"] = tk.Canvas(app["overview"], height=142, bg="#111821", highlightthickness=0)
    app["poster"].grid(row=3, column=0, sticky="ew", pady=(14, 10))
    app["poster"].bind("<Configure>", lambda *_args: draw_poster(app, *_args))
    label(app, app["overview"], "CAPACIDAD TOTAL", size=8, color=COLORS["muted"]).grid(
        row=4, column=0, sticky="w"
    )
    app["capacity_label"] = label(app, app["overview"], "", size=10, bold=True)
    app["capacity_label"].grid(row=5, column=0, sticky="w", pady=(3, 10))
    ttk.Separator(app["overview"]).grid(row=6, column=0, sticky="ew", pady=4)
    label(app, app["overview"], "Disponibilidad en tiempo real", size=9, bold=True).grid(
        row=7, column=0, sticky="w", pady=(8, 8)
    )
    metrics = tk.Frame(app["overview"], bg=COLORS["surface"])
    metrics.grid(row=8, column=0, sticky="ew")
    for index in range(3):
        metrics.columnconfigure(index, weight=1)
    app["available_metric"] = metric(app, metrics, 0, "LIBRES", COLORS["green"])
    app["selected_metric"] = metric(app, metrics, 1, "SELECCIONADOS", COLORS["blue"])
    app["occupied_metric"] = metric(app, metrics, 2, "OCUPADOS", COLORS["red"])
    app["availability_bar"] = tk.Canvas(
        app["overview"], height=5, bg=COLORS["surface_alt"], highlightthickness=0
    )
    app["availability_bar"].grid(row=9, column=0, sticky="ew", pady=(12, 12))
    app["availability_bar"].bind("<Configure>", lambda *_args: draw_availability(app, *_args))
    button(
        app, app["overview"], "＋  Agregar sala", lambda *_args: add_room(app, *_args), primary=True
    ).grid(row=10, column=0, sticky="ew", pady=(3, 6))
    button(
        app, app["overview"], "⚙  Editar configuración", lambda *_args: edit_room(app, *_args)
    ).grid(row=11, column=0, sticky="ew")
    app["room_lifecycle_button"] = button(
        app,
        app["overview"],
        "Eliminar sala",
        lambda *_args: room_lifecycle_action(app),
    )
    app["room_lifecycle_button"].grid(row=12, column=0, sticky="ew", pady=(6, 0))
    label(
        app,
        app["overview"],
        "Las salas deshabilitadas permiten consultar y liberar reservas, pero no crear nuevas.",
        size=8,
        color=COLORS["muted"],
        wraplength=250,
        justify="left",
    ).grid(row=13, column=0, sticky="w", pady=(12, 2))


# Dibuja una métrica pequeña y devuelve su etiqueta numérica para actualizarla.
def metric(app, parent, column, title, color):
    box = tk.Frame(parent, bg=COLORS["surface"])
    box.grid(row=0, column=column, sticky="w", padx=(0, 3))
    value = label(app, box, "0", size=18, color=color, bold=True)
    value.pack(anchor="w")
    label(app, box, title, size=7, color=COLORS["muted"]).pack(anchor="w")
    return value


# Actualiza la ilustración y el texto de la sala o función activa.
def draw_poster(app, _event=None):
    app["poster"].delete("all")
    width = max(app["poster"].winfo_width(), 240)
    height = 142
    app["poster"].create_rectangle(0, 0, width, height, fill="#131b28", outline="")
    app["poster"].create_rectangle(0, 0, width, height // 2, fill="#202738", outline="")
    app["poster"].create_oval(width * 0.62, 16, width * 0.78, 70, fill="#343753", outline="")
    for index, height_offset in enumerate((30, 52, 40, 65, 34, 55, 42)):
        x = index * width / 6
        app["poster"].create_rectangle(
            x,
            94 - height_offset / 2,
            x + width / 6 + 1,
            height,
            fill="#1c2934" if index % 2 else "#25333b",
            outline="",
        )
        for window_y in range(99, 132, 10):
            app["poster"].create_rectangle(
                x + 5, window_y, x + 8, window_y + 3, fill="#47535b", outline=""
            )
    app["poster"].create_rectangle(
        0, 78, width, height, fill="#0b1018", stipple="gray50", outline=""
    )
    room = get_room_view(app)
    funcion = get_selected_function(app, room)
    if not room:
        title = "Agrega una sala para comenzar"
        subtitle = "Sin sala seleccionada"
        badge = "SIN SALA"
    elif not funcion:
        title = "Sin función seleccionada"
        subtitle = f"{room['nombre']}  ·  Crea una función en Funciones"
        badge = "SIN FUNCIÓN"
    else:
        title = funcion.get("pelicula", "")
        subtitle = (
            f"{room['nombre']}  ·  {funcion.get('fecha', '')} "
            f"{funcion.get('hora_inicio', '')}-"
            f"{funcion.get('hora_fin', '')}  ·  "
            f"{funcion.get('estado', '')}"
        )
        badge = "FUNCIÓN ACTIVA"
    app["poster"].create_text(
        14, 18, anchor="nw", text=badge, fill="#c6bfdc", font=("Segoe UI", 7, "bold")
    )
    app["poster"].create_text(
        14, 78, anchor="sw", text=title, fill="white", font=("Segoe UI", 17, "bold")
    )
    app["poster"].create_text(
        14,
        99,
        anchor="nw",
        text=subtitle,
        fill="#c1c2cc",
        font=("Segoe UI", 8),
    )


# Muestra en la barra qué parte de los asientos sigue disponible u ocupada.
def draw_availability(app, _event=None):
    app["availability_bar"].delete("all")
    room = get_room_view(app)
    if room is None:
        return
    width = max(app["availability_bar"].winfo_width(), 1)
    total = int(
        room.get("total_asientos")
        or sum(r["asientos"] for r in room.get("filas_config", []))
    )
    occupied = len(room["reservas"]) if room.get("funcion") else 0
    occupied_width = width * occupied / total if total else 0
    app["availability_bar"].create_rectangle(
        0, 0, max(width - occupied_width, 0), 5, fill=COLORS["green"], outline=""
    )
    if occupied_width > 0:
        app["availability_bar"].create_rectangle(
            width - occupied_width, 0, width, 5, fill=COLORS["red"], outline=""
        )


# Construye el mapa de asientos y sus controles de reserva y configuración.
def build_seat_view(app):
    app["seat_view"] = tk.Frame(app["content"], bg=COLORS["background"])
    app["seat_view"].grid(row=0, column=1, sticky="nsew")
    app["seat_view"].columnconfigure(0, weight=1)
    app["seat_view"].rowconfigure(1, weight=1)
    top = tk.Frame(app["seat_view"], bg=COLORS["background"])
    top.grid(row=0, column=0, sticky="ew", pady=(0, 12))
    top.columnconfigure(0, weight=1)
    left = tk.Frame(top, bg=COLORS["background"])
    left.grid(row=0, column=0, sticky="w")
    label(app, left, "Distribución de asientos", size=17, bold=True, bg=COLORS["background"]).pack(
        anchor="w"
    )
    app["map_subtitle"] = label(
        app, left, "", size=9, color=COLORS["muted"], bg=COLORS["background"]
    )
    app["map_subtitle"].pack(anchor="w", pady=(3, 0))
    app["dimensions_badge"] = label(
        app, top, "", size=8, color=COLORS["muted"], bg=COLORS["surface"], padx=10, pady=7
    )
    app["dimensions_badge"].grid(row=0, column=1, sticky="e")
    app["map_card"] = card_panel(app, app["seat_view"], padding=12)
    app["map_card"].grid(row=1, column=0, sticky="nsew")
    app["map_card"].columnconfigure(0, weight=1)
    app["map_card"].rowconfigure(1, weight=1)
    app["screen_canvas"] = tk.Canvas(
        app["map_card"], height=42, bg=COLORS["surface"], highlightthickness=0
    )
    app["screen_canvas"].grid(row=0, column=0, sticky="ew", pady=(0, 8))
    app["screen_canvas"].bind("<Configure>", lambda *_args: draw_screen(app, *_args))
    map_area = tk.Frame(app["map_card"], bg=COLORS["surface"])
    map_area.grid(row=1, column=0, sticky="nsew")
    map_area.columnconfigure(0, weight=1)
    map_area.rowconfigure(0, weight=1)
    app["canvas"] = tk.Canvas(map_area, highlightthickness=0, background=COLORS["surface"])
    vertical_scroll = ttk.Scrollbar(
        map_area, orient="vertical", command=app["canvas"].yview, style="Dark.Vertical.TScrollbar"
    )
    horizontal_scroll = ttk.Scrollbar(
        map_area,
        orient="horizontal",
        command=app["canvas"].xview,
        style="Dark.Horizontal.TScrollbar",
    )
    app["canvas"].configure(
        yscrollcommand=vertical_scroll.set, xscrollcommand=horizontal_scroll.set
    )
    app["canvas"].grid(row=0, column=0, sticky="nsew")
    vertical_scroll.grid(row=0, column=1, sticky="ns")
    horizontal_scroll.grid(row=1, column=0, sticky="ew")
    app["seat_grid"] = tk.Frame(app["canvas"], bg=COLORS["surface"], padx=14, pady=10)
    app["canvas_window"] = app["canvas"].create_window((0, 0), window=app["seat_grid"], anchor="nw")
    app["seat_grid"].bind("<Configure>", lambda *_args: update_scroll_region(app, *_args))
    selection_bar = tk.Frame(app["map_card"], bg=COLORS["surface_alt"], padx=12, pady=10)
    selection_bar.grid(row=2, column=0, sticky="ew", pady=(10, 0))
    selection_bar.columnconfigure(0, weight=1)
    app["selection_summary"] = label(
        app,
        selection_bar,
        "Ningún asiento seleccionado",
        size=9,
        color=COLORS["muted"],
        bg=COLORS["surface_alt"],
    )
    app["selection_summary"].grid(row=0, column=0, sticky="w")
    app["clear_selection_button"] = button(
        app, selection_bar, "Limpiar", lambda *_args: clear_selection(app, *_args), compact=True
    )
    app["clear_selection_button"].grid(row=0, column=1, padx=(8, 6))
    app["reserve_button"] = button(
        app,
        selection_bar,
        "✓  Reservar asientos",
        lambda *_args: reserve_selected(app, *_args),
        primary=True,
    )
    app["reserve_button"].grid(row=0, column=2)
    app["clear_room_button"] = button(
        app,
        selection_bar,
        "Limpiar sala",
        lambda *_args: clear_room_reservations_action(app, *_args),
        compact=True,
    )
    app["clear_room_button"].grid(row=0, column=3, padx=(6, 0))
    legend = tk.Frame(app["map_card"], bg=COLORS["surface"])
    legend.grid(row=3, column=0, sticky="ew", pady=(10, 0))
    legend_item(app, legend, COLORS["green"], "Disponible").pack(side="left", padx=(0, 16))
    legend_item(app, legend, COLORS["blue"], "Seleccionado").pack(side="left", padx=16)
    legend_item(app, legend, COLORS["red"], "Ocupado").pack(side="left", padx=16)


# Crea una referencia de color para explicar el estado de los asientos.
def legend_item(app, parent, color, text):
    item = tk.Frame(parent, bg=COLORS["surface"])
    tk.Label(item, text="●", bg=COLORS["surface"], fg=color, font=("Segoe UI", 9)).pack(
        side="left", padx=(0, 5)
    )
    label(app, item, text, size=8, color=COLORS["muted"]).pack(side="left")
    return item


# Dibuja el arco que representa la pantalla frente a las filas.
def draw_screen(app, event=None):
    app["screen_canvas"].delete("all")
    width = event.width if event else app["screen_canvas"].winfo_width()
    if width < 40:
        return
    center = width / 2
    app["screen_canvas"].create_arc(
        center - width * 0.34,
        6,
        center + width * 0.34,
        63,
        start=8,
        extent=164,
        style="arc",
        outline="#8579ed",
        width=2,
    )
    app["screen_canvas"].create_text(
        center, 25, text="P A N T A L L A", fill=COLORS["muted"], font=("Segoe UI", 7, "bold")
    )


# Prepara la tabla donde se consultan las reservas de la sala.
def build_reservations_view(app):
    app["reservations_view"] = tk.Frame(app["content"], bg=COLORS["background"])
    app["reservations_view"].grid(row=0, column=1, sticky="nsew")
    app["reservations_view"].columnconfigure(0, weight=1)
    app["reservations_view"].rowconfigure(1, weight=1)
    heading = tk.Frame(app["reservations_view"], bg=COLORS["background"])
    heading.grid(row=0, column=0, sticky="ew", pady=(0, 12))
    label(app, heading, "Reservas", size=17, bold=True, bg=COLORS["background"]).pack(anchor="w")
    label(
        app,
        heading,
        "Entradas registradas para la sala seleccionada.",
        size=9,
        color=COLORS["muted"],
        bg=COLORS["background"],
    ).pack(anchor="w", pady=(3, 0))
    card = card_panel(app, app["reservations_view"], padding=10)
    card.grid(row=1, column=0, sticky="nsew")
    card.columnconfigure(0, weight=1)
    card.rowconfigure(0, weight=1)
    columns = ("ubicacion", "ticket", "sala")
    app["reservations_table"] = ttk.Treeview(
        card, columns=columns, show="headings", style="Dark.Treeview"
    )
    for column, title, width in (
        ("ubicacion", "ASIENTO", 120),
        ("ticket", "NÚMERO DE ENTRADA", 220),
        ("sala", "SALA", 240),
    ):
        app["reservations_table"].heading(column, text=title)
        app["reservations_table"].column(column, width=width, anchor="w")
    app["reservations_table"].grid(row=0, column=0, sticky="nsew")
    scroll = ttk.Scrollbar(
        card,
        orient="vertical",
        command=app["reservations_table"].yview,
        style="Dark.Vertical.TScrollbar",
    )
    scroll.grid(row=0, column=1, sticky="ns")
    app["reservations_table"].configure(yscrollcommand=scroll.set)
    app["reservations_table"].bind("<Double-1>", lambda *_args: release_from_table(app, *_args))


# Prepara la tabla y los botones para gestionar funciones de la sala.
def build_functions_view(app):
    app["functions_view"] = tk.Frame(app["content"], bg=COLORS["background"])
    app["functions_view"].grid(row=0, column=1, sticky="nsew")
    app["functions_view"].columnconfigure(0, weight=1)
    app["functions_view"].rowconfigure(1, weight=1)
    heading = tk.Frame(app["functions_view"], bg=COLORS["background"])
    heading.grid(row=0, column=0, sticky="ew", pady=(0, 12))
    left = tk.Frame(heading, bg=COLORS["background"])
    left.pack(side="left", fill="x", expand=True)
    label(app, left, "Funciones", size=17, bold=True, bg=COLORS["background"]).pack(anchor="w")
    app["functions_subtitle"] = label(
        app,
        left,
        "Gestiona las funciones futuras de la sala seleccionada.",
        size=9,
        color=COLORS["muted"],
        bg=COLORS["background"],
    )
    app["functions_subtitle"].pack(anchor="w", pady=(3, 0))
    actions = tk.Frame(heading, bg=COLORS["background"])
    actions.pack(side="right")
    app["add_function_button"] = button(
        app, actions, "＋  Crear función", lambda: add_function_action(app), primary=True
    )
    app["add_function_button"].pack(side="left")

    card = card_panel(app, app["functions_view"], padding=10)
    card.grid(row=1, column=0, sticky="nsew")
    card.columnconfigure(0, weight=1)
    card.rowconfigure(0, weight=1)
    columns = ("fecha", "inicio", "fin", "pelicula", "estado", "ocupados")
    app["functions_table"] = ttk.Treeview(
        card, columns=columns, show="headings", style="Dark.Treeview"
    )
    for column, title, width in (
        ("fecha", "FECHA", 110),
        ("inicio", "INICIO", 90),
        ("fin", "FIN", 90),
        ("pelicula", "PELÍCULA", 260),
        ("estado", "ESTADO", 190),
        ("ocupados", "OCUPADOS", 90),
    ):
        app["functions_table"].heading(column, text=title)
        app["functions_table"].column(column, width=width, anchor="w")
    app["functions_table"].grid(row=0, column=0, sticky="nsew")
    scroll = ttk.Scrollbar(
        card,
        orient="vertical",
        command=app["functions_table"].yview,
        style="Dark.Vertical.TScrollbar",
    )
    scroll.grid(row=0, column=1, sticky="ns")
    app["functions_table"].configure(yscrollcommand=scroll.set)
    app["functions_table"].bind("<<TreeviewSelect>>", lambda *_args: on_function_selected(app))
    app["functions_table"].bind(
        "<Double-1>", lambda *_args: reschedule_function_action(app)
    )

    footer = tk.Frame(card, bg=COLORS["surface"])
    footer.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
    app["function_status_label"] = label(
        app,
        footer,
        "",
        size=9,
        color=COLORS["muted"],
        bg=COLORS["surface"],
    )
    app["function_status_label"].pack(side="left")
    buttons = tk.Frame(footer, bg=COLORS["surface"])
    buttons.pack(side="right")
    app["reschedule_function_button"] = button(
        app, buttons, "Reprogramar", lambda: reschedule_function_action(app), compact=True
    )
    app["reschedule_function_button"].configure(state="disabled")
    app["reschedule_function_button"].pack(side="left", padx=(0, 8))
    app["delete_function_button"] = button(
        app, buttons, "Eliminar", lambda: delete_function_action(app), danger=True, compact=True
    )
    app["delete_function_button"].pack(side="left")


# Vuelve a cargar la tabla de funciones y marca la que está activa.
def refresh_functions(app):
    if "functions_table" not in app:
        return
    for item in app["functions_table"].get_children():
        app["functions_table"].delete(item)
    room_id = app.get("active_room_id")
    if not room_id:
        app["add_function_button"].configure(state="disabled")
        app["reschedule_function_button"].configure(state="disabled")
        app["function_status_label"].configure(text="Selecciona una sala.")
        return
    room = get_room(app["store"], room_id)
    app["add_function_button"].configure(
        state="normal" if room and room["habilitada"] else "disabled"
    )
    try:
        functions = list_functions(app["store"], room_id)
    except (OSError, ValueError) as error:
        messagebox.showerror("Error al cargar funciones", str(error), parent=app["root"])
        functions = []
    for funcion in functions:
        estado = funcion["estado"]
        if funcion["id_funcion_origen"] is not None:
            estado += " · REPROGRAMADA"
        if any(
            item["id_funcion_origen"] == funcion["id_funcion"] for item in functions
        ):
            estado += " · REEMPLAZADA"
        app["functions_table"].insert(
            "",
            tk.END,
            iid=str(funcion["id_funcion"]),
            values=(
                funcion["fecha"],
                funcion["hora_inicio"],
                funcion["hora_fin"],
                funcion["pelicula"],
                estado,
                funcion["ocupados"],
            ),
        )
    if app.get("active_function_id"):
        iid = str(app["active_function_id"])
        if iid in app["functions_table"].get_children(""):
            app["functions_table"].selection_set(iid)
            app["functions_table"].see(iid)
    update_reschedule_button(app)
    app["function_status_label"].configure(
        text=(
            f"Función activa: {format_function_label(get_selected_function(app))}"
            if app.get("active_function_id")
            else "No hay una función seleccionada. Crea una función para gestionar reservas."
        )
    )


# Solo deja reprogramar funciones programadas en salas habilitadas.
def update_reschedule_button(app):
    funcion = get_selected_function(app)
    room_id = app.get("active_room_id")
    room = get_room(app["store"], room_id) if room_id else None
    can_reschedule = bool(
        room and room["habilitada"] and funcion and funcion["estado"] == "PROGRAMADA"
    )
    app["reschedule_function_button"].configure(
        state="normal" if can_reschedule else "disabled"
    )


# Conserva la función activa si pertenece a la sala; si no, elige otra.
def ensure_active_function_for_room(app):
    room_id = app.get("active_room_id")
    if not room_id:
        app["active_function_id"] = None
        return
    try:
        functions = list_functions(app["store"], room_id)
    except (OSError, ValueError):
        functions = []
    ids = [f["id_funcion"] for f in functions]
    if app.get("active_function_id") in ids:
        return
    app["active_function_id"] = ids[0] if ids else None


# Cambia la función activa y refresca los datos que dependen de ella.
def on_function_selected(app):
    selection = app["functions_table"].selection()
    if not selection:
        return
    app["active_function_id"] = int(selection[0])
    app["selected_seats"].clear()
    update_reschedule_button(app)
    if "function_status_label" in app:
        app["function_status_label"].configure(
            text=f"Función activa: {format_function_label(get_selected_function(app))}"
        )
    render_room(app)
    refresh_reservations(app)
    draw_poster(app)


# Abre el formulario para crear una función o reprogramar una existente.
def function_dialog(app, title, funcion=None):
    dialog = tk.Toplevel(app["root"])
    dialog.title(title)
    dialog.configure(bg=COLORS["background"])
    dialog.transient(app["root"])
    dialog.resizable(False, False)
    dialog.grab_set()
    frame = ttk.Frame(dialog, padding=16)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(1, weight=1)
    entries = {}
    movie_combo = None
    row_offset = 0
    if funcion is None:
        ttk.Label(frame, text="Película").grid(row=0, column=0, sticky="w", pady=6, padx=(0, 10))
        movies = list_movies(app["store"])
        movie_combo = ttk.Combobox(
            frame,
            state="readonly",
            width=34,
            values=[movie["titulo"] for movie in movies],
        )
        movie_combo.grid(row=0, column=1, sticky="ew", pady=6)
        if movies:
            movie_combo.set(movies[0]["titulo"])
        ttk.Button(
            frame,
            text="Administrar películas",
            command=lambda: manage_movies_dialog(app, dialog, movie_combo),
        ).grid(row=0, column=2, padx=(8, 0), pady=6)
        row_offset = 1
    else:
        ttk.Label(
            frame,
            text=f"Película: {funcion.get('pelicula', '')} (no se cambia al reprogramar)",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        row_offset = 1

    fields = [
        ("Fecha (AAAA-MM-DD)", "fecha", funcion.get("fecha", "") if funcion else ""),
        (
            "Hora de inicio (HH:MM)",
            "hora_inicio",
            funcion.get("hora_inicio", "") if funcion else "",
        ),
        ("Hora de fin (HH:MM)", "hora_fin", funcion.get("hora_fin", "") if funcion else ""),
    ]
    for index, (label_text, key, value) in enumerate(fields):
        ttk.Label(frame, text=label_text).grid(
            row=index + row_offset, column=0, sticky="w", pady=6, padx=(0, 10)
        )
        entry = ttk.Entry(frame, width=34)
        entry.grid(row=index + row_offset, column=1, columnspan=2, sticky="ew", pady=6)
        entry.insert(0, str(value))
        entries[key] = entry
    result = {"value": None}

    # Valida el horario y exige una película del catálogo al crear.
    def submit():
        value = {key: entry.get().strip() for key, entry in entries.items()}
        if movie_combo is not None:
            pelicula = movie_combo.get().strip()
            if not pelicula:
                messagebox.showwarning(
                    "Película obligatoria",
                    "Agrega una película desde Administrar películas y selecciónala.",
                    parent=dialog,
                )
                return
            value["pelicula"] = pelicula
        if not all(value.values()):
            messagebox.showwarning(
                "Datos obligatorios",
                "Completa la fecha, la hora de inicio y la hora de fin.",
                parent=dialog,
            )
            return
        result["value"] = value
        dialog.destroy()

    footer = ttk.Frame(frame)
    footer.grid(
        row=len(fields) + row_offset,
        column=0,
        columnspan=3,
        sticky="e",
        pady=(14, 0),
    )
    ttk.Button(footer, text="Cancelar", command=dialog.destroy).pack(side="left", padx=4)
    ttk.Button(footer, text="Guardar", command=submit).pack(side="left", padx=4)
    dialog.bind("<Return>", lambda _event: submit())
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    (movie_combo if movie_combo is not None else entries["fecha"]).focus_set()
    app["root"].wait_window(dialog)
    return result["value"]


# Muestra el catálogo y habilita editar o eliminar solo películas sin funciones.
def manage_movies_dialog(app, parent, movie_combo=None):
    dialog = tk.Toplevel(parent)
    dialog.title("Administrar películas")
    dialog.configure(bg=COLORS["background"])
    dialog.transient(parent)
    dialog.resizable(False, False)
    dialog.grab_set()
    frame = ttk.Frame(dialog, padding=14)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(0, weight=1)

    movies_table = ttk.Treeview(
        frame,
        columns=("titulo", "funciones"),
        show="headings",
        height=10,
        style="Dark.Treeview",
    )
    movies_table.heading("titulo", text="PELÍCULA")
    movies_table.heading("funciones", text="FUNCIONES")
    movies_table.column("titulo", width=340, anchor="w")
    movies_table.column("funciones", width=100, anchor="center")
    movies_table.grid(row=0, column=0, columnspan=2, sticky="nsew")
    movies_by_id = {}

    status_label = ttk.Label(
        frame,
        text="Las películas vinculadas a funciones no se pueden editar ni eliminar.",
        foreground=COLORS["muted"],
    )
    status_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=(10, 0))

    # Cambia el estado de los botones según la película seleccionada.
    def update_actions(_event=None):
        selection = movies_table.selection()
        movie = movies_by_id.get(int(selection[0])) if selection else None
        allowed = movie is not None and movie["funciones"] == 0
        edit_button.configure(state="normal" if allowed else "disabled")
        delete_button.configure(state="normal" if allowed else "disabled")
        if movie and movie["funciones"]:
            status_label.configure(
                text="Esta película está vinculada a funciones y no se puede modificar."
            )
        else:
            status_label.configure(
                text="Las películas vinculadas a funciones no se pueden editar ni eliminar."
            )

    # Recarga el catálogo y conserva la selección si todavía existe.
    def refresh_movies(selected_id=None):
        for item in movies_table.get_children():
            movies_table.delete(item)
        movies_by_id.clear()
        for movie in list_movies(app["store"]):
            movie_id = movie["id_pelicula"]
            movies_by_id[movie_id] = movie
            movies_table.insert(
                "",
                tk.END,
                iid=str(movie_id),
                values=(movie["titulo"], movie["funciones"]),
            )
        if selected_id is not None and str(selected_id) in movies_table.get_children(""):
            movies_table.selection_set(str(selected_id))
        update_actions()

    # Añade un título nuevo al catálogo.
    def add_movie_action():
        titulo = movie_title_dialog(app, dialog)
        if titulo is None:
            return
        try:
            movie_id = add_movie(app["store"], titulo)
        except (OSError, ValueError) as error:
            messagebox.showerror("No se pudo agregar la película", str(error), parent=dialog)
            return
        refresh_movies(movie_id)

    # Cambia el título cuando la película todavía no tiene funciones.
    def edit_movie_action():
        selection = movies_table.selection()
        movie = movies_by_id.get(int(selection[0])) if selection else None
        if movie is None or movie["funciones"]:
            return
        titulo = movie_title_dialog(app, dialog, movie["titulo"])
        if titulo is None:
            return
        try:
            update_movie(app["store"], movie["id_pelicula"], titulo)
        except (OSError, ValueError) as error:
            messagebox.showerror("No se pudo editar la película", str(error), parent=dialog)
            return
        refresh_movies(movie["id_pelicula"])

    # Elimina la película seleccionada si ninguna función la tiene asignada.
    def delete_movie_action():
        selection = movies_table.selection()
        movie = movies_by_id.get(int(selection[0])) if selection else None
        if movie is None or movie["funciones"]:
            return
        if not messagebox.askyesno(
            "Eliminar película",
            f"¿Deseas eliminar '{movie['titulo']}' del catálogo?",
            parent=dialog,
        ):
            return
        try:
            delete_movie(app["store"], movie["id_pelicula"])
        except (OSError, ValueError) as error:
            messagebox.showerror("No se pudo eliminar la película", str(error), parent=dialog)
            return
        refresh_movies()

    # Actualiza el selector de la función cuando se cierra el administrador.
    def close_dialog():
        if movie_combo is not None:
            _refresh_movie_combo(app["store"], movie_combo)
        dialog.destroy()

    movies_table.bind("<<TreeviewSelect>>", update_actions)
    buttons = ttk.Frame(frame)
    buttons.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(12, 0))
    ttk.Button(buttons, text="Agregar", command=add_movie_action).pack(side="left", padx=(0, 6))
    edit_button = ttk.Button(buttons, text="Editar", command=edit_movie_action, state="disabled")
    edit_button.pack(side="left", padx=6)
    delete_button = ttk.Button(
        buttons, text="Eliminar", command=delete_movie_action, state="disabled"
    )
    delete_button.pack(side="left", padx=6)
    ttk.Button(buttons, text="Cerrar", command=close_dialog).pack(side="right")
    refresh_movies()
    dialog.protocol("WM_DELETE_WINDOW", close_dialog)
    app["root"].wait_window(dialog)
    if parent.winfo_exists():
        parent.grab_set()


# Sincroniza las opciones del selector al volver del administrador.
def _refresh_movie_combo(store, movie_combo):
    titles = [movie["titulo"] for movie in list_movies(store)]
    current = movie_combo.get()
    movie_combo.configure(values=titles)
    if current in titles:
        movie_combo.set(current)
    elif titles:
        movie_combo.set(titles[0])
    else:
        movie_combo.set("")


# Pide el título de una película nueva o de una que se pueda editar.
def movie_title_dialog(app, parent, title=None):
    dialog = tk.Toplevel(parent)
    dialog.title("Película")
    dialog.transient(parent)
    dialog.resizable(False, False)
    dialog.grab_set()
    frame = ttk.Frame(dialog, padding=14)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Título").grid(row=0, column=0, sticky="w", pady=(0, 6))
    entry = ttk.Entry(frame, width=38)
    entry.grid(row=1, column=0, sticky="ew")
    if title:
        entry.insert(0, title)
    result = {"value": None}

    # Valida el título antes de devolverlo al administrador.
    def submit():
        value = entry.get().strip()
        if not value:
            messagebox.showwarning(
                "Título obligatorio",
                "Escribe el título de la película.",
                parent=dialog,
            )
            return
        result["value"] = value
        dialog.destroy()

    buttons = ttk.Frame(frame)
    buttons.grid(row=2, column=0, sticky="e", pady=(12, 0))
    ttk.Button(buttons, text="Cancelar", command=dialog.destroy).pack(side="left", padx=4)
    ttk.Button(buttons, text="Guardar", command=submit).pack(side="left", padx=4)
    dialog.bind("<Return>", lambda _event: submit())
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    entry.focus_set()
    app["root"].wait_window(dialog)
    if parent.winfo_exists():
        parent.grab_set()
    return result["value"]


# Crea una función para la sala activa y actualiza las vistas relacionadas.
def add_function_action(app):
    room_id = app.get("active_room_id")
    if not room_id:
        messagebox.showinfo("Crear función", "Primero selecciona una sala.", parent=app["root"])
        return
    room = get_room(app["store"], room_id)
    if room is None:
        messagebox.showinfo(
            "Crear función", "La sala seleccionada ya no existe.", parent=app["root"]
        )
        return
    if not room["habilitada"]:
        messagebox.showinfo(
            "Sala deshabilitada",
            "Vuelve a habilitar la sala para crear nuevas funciones.",
            parent=app["root"],
        )
        return
    values = function_dialog(app, "Crear función")
    if values is None:
        return
    try:
        function_id = add_function(app["store"], room_id, values)
    except (OSError, ValueError) as error:
        messagebox.showerror("Error al crear función", str(error), parent=app["root"])
        return
    app["active_function_id"] = function_id
    app["selected_seats"].clear()
    record_activity(
        app,
        f"Función creada · {values['pelicula']} · {values['fecha']} {values['hora_inicio']}",
    )
    refresh_functions(app)
    render_room(app)
    refresh_reservations(app)
    draw_poster(app)


# Cambia la fecha y el horario de la función activa, sin cambiar la película.
def reschedule_function_action(app):
    if not app.get("active_function_id"):
        messagebox.showinfo("Reprogramar función", "Selecciona una función.", parent=app["root"])
        return
    funcion = get_selected_function(app)
    if not funcion:
        return
    room = get_room(app["store"], app.get("active_room_id"))
    if not room or not room["habilitada"] or funcion["estado"] != "PROGRAMADA":
        messagebox.showinfo(
            "Función no disponible",
            "Solo se pueden reprogramar funciones programadas en salas habilitadas.",
            parent=app["root"],
        )
        return
    values = function_dialog(app, "Reprogramar función", funcion)
    if values is None:
        return
    original_function_id = app["active_function_id"]
    try:
        new_function_id = reschedule_function(app["store"], original_function_id, values)
    except (OSError, ValueError) as error:
        messagebox.showerror("Error al reprogramar función", str(error), parent=app["root"])
        return
    app["active_function_id"] = new_function_id
    app["selected_seats"].clear()
    record_activity(
        app,
        f"Función #{original_function_id} cancelada y reprogramada como "
        f"#{new_function_id} · {funcion['pelicula']} · "
        f"{values['fecha']} {values['hora_inicio']}",
    )
    refresh_functions(app)
    render_room(app)
    refresh_reservations(app)
    draw_poster(app)


# Pide confirmación, elimina la función y selecciona otra si queda disponible.
def delete_function_action(app):
    if not app.get("active_function_id"):
        messagebox.showinfo("Eliminar función", "Selecciona una función.", parent=app["root"])
        return
    funcion = get_selected_function(app)
    if not funcion:
        return
    confirmed = messagebox.askyesno(
        "Eliminar función",
        f"¿Deseas eliminar la función '{funcion.get('pelicula', '')}' "
        f"del {funcion.get('fecha', '')}?\n\n"
        "Si tiene reservas ocupadas, no se podrá eliminar.",
        parent=app["root"],
    )
    if not confirmed:
        return
    try:
        delete_function(app["store"], app["active_function_id"])
    except (OSError, ValueError) as error:
        messagebox.showerror("No se pudo eliminar la función", str(error), parent=app["root"])
        return
    record_activity(
        app,
        f"Función eliminada · {funcion.get('pelicula', '')} · {funcion.get('fecha', '')}",
    )
    app["active_function_id"] = None
    app["selected_seats"].clear()
    ensure_active_function_for_room(app)
    refresh_functions(app)
    render_room(app)
    refresh_reservations(app)
    draw_poster(app)



# Arma la lista donde se muestran las operaciones recientes de esta sesión.
def build_activity_view(app):
    app["activity_view"] = tk.Frame(app["content"], bg=COLORS["background"])
    app["activity_view"].grid(row=0, column=1, sticky="nsew")
    app["activity_view"].columnconfigure(0, weight=1)
    app["activity_view"].rowconfigure(1, weight=1)
    heading = tk.Frame(app["activity_view"], bg=COLORS["background"])
    heading.grid(row=0, column=0, sticky="ew", pady=(0, 12))
    label(app, heading, "Actividad reciente", size=17, bold=True, bg=COLORS["background"]).pack(
        anchor="w"
    )
    label(
        app,
        heading,
        "Historial de operaciones de esta sesión.",
        size=9,
        color=COLORS["muted"],
        bg=COLORS["background"],
    ).pack(anchor="w", pady=(3, 0))
    app["activity_card"] = card_panel(app, app["activity_view"], padding=12)
    app["activity_card"].grid(row=1, column=0, sticky="nsew")
    app["activity_card"].columnconfigure(0, weight=1)
    app["activity_card"].rowconfigure(0, weight=1)
    app["activity_list"] = tk.Listbox(
        app["activity_card"],
        bg=COLORS["surface"],
        fg=COLORS["text"],
        selectbackground="#302b55",
        selectforeground=COLORS["text"],
        relief="flat",
        borderwidth=0,
        highlightthickness=0,
        font=("Segoe UI", 10),
        activestyle="none",
    )
    app["activity_list"].grid(row=0, column=0, sticky="nsew")
    scroll = ttk.Scrollbar(
        app["activity_card"],
        orient="vertical",
        command=app["activity_list"].yview,
        style="Dark.Vertical.TScrollbar",
    )
    scroll.grid(row=0, column=1, sticky="ns")
    app["activity_list"].configure(yscrollcommand=scroll.set)


# Cambia la sección visible y actualiza sus datos cuando hace falta.
def show_view(app, view):
    app["current_view"] = view
    for name, frame in (
        ("asientos", app["seat_view"]),
        ("reservas", app["reservations_view"]),
        ("funciones", app["functions_view"]),
        ("actividad", app["activity_view"]),
    ):
        frame.grid_remove()
        button = app["nav_buttons"][name]
        if name == view:
            button.configure(fg=COLORS["purple_light"], highlightthickness=0, relief="flat")
        else:
            button.configure(
                fg=COLORS["muted"], highlightthickness=0, underline=0, relief="flat"
            )
        if name == view:
            frame.grid()
    app["overview"].grid()
    if view == "asientos":
        render_room(app)
    elif view == "reservas":
        refresh_reservations(app)
    elif view == "funciones":
        refresh_functions(app)


# Añade una operación al historial y actualiza la hora del pie de pantalla.
def record_activity(app, text):
    timestamp = datetime.now().strftime("%H:%M")
    app["activity_entries"].insert(0, f"{timestamp}   ·   {text}")
    app["activity_list"].delete(0, tk.END)
    for entry in app["activity_entries"]:
        app["activity_list"].insert(tk.END, entry)
    app["footer_time"].configure(
        text=f"Última actualización: {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    )


# Ajusta el área desplazable al tamaño actual del mapa de asientos.
def update_scroll_region(app, _event=None):
    app["canvas"].configure(scrollregion=app["canvas"].bbox("all"))


# Recarga las salas y sincroniza la selección, funciones y vistas.
def refresh_rooms(app):
    app["room_ids_by_label"].clear()
    labels = []
    rooms = list_rooms(app["store"])
    for room in rooms:
        status = "" if room["habilitada"] else "  ·  Deshabilitada"
        label = f"{room['id']}  ·  {room['nombre']}{status}"
        labels.append(label)
        app["room_ids_by_label"][label] = room["id"]
    app["room_combo"]["values"] = labels
    if app["active_room_id"] and get_room(app["store"], app["active_room_id"]) is not None:
        selected = next(
            (
                label
                for label, room_id in app["room_ids_by_label"].items()
                if room_id == app["active_room_id"]
            ),
            "",
        )
        if selected:
            app["room_combo"].set(selected)
    elif labels:
        app["active_room_id"] = app["room_ids_by_label"][labels[0]]
        app["room_combo"].set(labels[0])
    else:
        app["active_room_id"] = None
        app["active_function_id"] = None
        app["room_combo"].set("")
    active_room = (
        get_room(app["store"], app["active_room_id"]) if app["active_room_id"] else None
    )
    if active_room is None:
        app["room_lifecycle_button"].configure(text="Eliminar sala", state="disabled")
    else:
        if active_room["tiene_funciones"]:
            action_text = "Deshabilitar sala" if active_room["habilitada"] else "Habilitar sala"
        else:
            action_text = "Eliminar sala"
        app["room_lifecycle_button"].configure(text=action_text, state="normal")
    app["room_count_label"].configure(text=f"{len(rooms):02d} SALA(S)")
    ensure_active_function_for_room(app)
    refresh_functions(app)
    refresh_reservations(app)
    render_room(app)
    draw_poster(app)


# Llena la tabla con las reservas de la función que está seleccionada.
def refresh_reservations(app):
    for item in app["reservations_table"].get_children():
        app["reservations_table"].delete(item)
    room = get_room_view(app)
    if room is None:
        return
    for position, reservation in sorted(
        room["reservas"].items(), key=lambda item: tuple(map(int, item[0].split("_")))
    ):
        row, seat = map(int, position.split("_"))
        app["reservations_table"].insert(
            "",
            tk.END,
            iid=position,
            values=(seat_label(row, seat), reservation["ticket"], room["nombre"]),
        )


# Al elegir otra sala, reinicia la selección y carga sus datos.
def on_room_selected(app, _event=None):
    app["active_room_id"] = app["room_ids_by_label"].get(app["room_combo"].get())
    app["active_function_id"] = None
    app["selected_seats"].clear()
    ensure_active_function_for_room(app)
    refresh_functions(app)
    render_room(app)
    refresh_reservations(app)
    draw_poster(app)


# Copia del diseño solo los datos que hacen falta para editarlo.
def _room_layout_payload(room):
    return {
        "nombre": room["nombre"],
        "filas_config": [
            {"id_fila": row["id_fila"], "asientos": int(row["asientos"])}
            for row in room.get("filas_config", [])
        ],
    }


# Guarda un cambio en las filas de la sala y refresca la pantalla.
def _apply_room_layout_change(app, room, filas_config, activity=None):
    try:
        update_room(
            app["store"],
            room["id"],
            {
                "nombre": room["nombre"],
                "filas_config": filas_config,
            },
        )
    except (OSError, ValueError) as error:
        messagebox.showerror("No se pudo modificar la sala", str(error), parent=app["root"])
        return
    if activity:
        record_activity(app, activity)
    refresh_rooms(app)


# Agrega un asiento a la fila indicada, respetando el máximo permitido.
def add_seat_to_row(app, row_index):
    room = get_room(app["store"], app["active_room_id"]) if app["active_room_id"] else None
    if room is None:
        return
    layout = _room_layout_payload(room)["filas_config"]
    if row_index < 0 or row_index >= len(layout):
        return
    if layout[row_index]["asientos"] >= MAX_ASIENTOS_POR_FILA:
        messagebox.showinfo(
            "Límite de asientos",
            f"Cada fila permite como máximo {MAX_ASIENTOS_POR_FILA} asientos.",
            parent=app["root"],
        )
        return
    layout[row_index]["asientos"] += 1
    _apply_room_layout_change(
        app, room, layout, f"Asiento agregado en fila {row_letter(row_index)} · {room['nombre']}"
    )


# Quita el último asiento de la fila si queda al menos uno.
def remove_seat_from_row(app, row_index):
    room = get_room(app["store"], app["active_room_id"]) if app["active_room_id"] else None
    if room is None:
        return
    layout = _room_layout_payload(room)["filas_config"]
    if row_index < 0 or row_index >= len(layout):
        return
    if layout[row_index]["asientos"] <= 1:
        messagebox.showinfo(
            "Límite de asientos",
            "Cada fila debe tener al menos 1 asiento.",
            parent=app["root"],
        )
        return
    layout[row_index]["asientos"] -= 1
    _apply_room_layout_change(
        app, room, layout, f"Asiento quitado en fila {row_letter(row_index)} · {room['nombre']}"
    )


# Añade una fila al final usando como guía el tamaño de la última.
def add_row_end(app):
    room = get_room(app["store"], app["active_room_id"]) if app["active_room_id"] else None
    if room is None:
        return
    layout = _room_layout_payload(room)["filas_config"]
    if len(layout) >= MAX_FILAS:
        messagebox.showinfo(
            "Límite de filas",
            f"La sala permite como máximo {MAX_FILAS} filas.",
            parent=app["root"],
        )
        return
    default_seats = layout[-1]["asientos"] if layout else 8
    layout.append({"id_fila": None, "asientos": int(default_seats)})
    _apply_room_layout_change(app, room, layout, f"Fila agregada · {room['nombre']}")


# Quita la fila indicada, siempre que la sala conserve al menos una.
def remove_row(app, row_index):
    room = get_room(app["store"], app["active_room_id"]) if app["active_room_id"] else None
    if room is None:
        return
    layout = _room_layout_payload(room)["filas_config"]
    if row_index < 0 or row_index >= len(layout):
        return
    if len(layout) <= 1:
        messagebox.showinfo(
            "Límite de filas",
            "La sala debe tener al menos una fila.",
            parent=app["root"],
        )
        return
    layout.pop(row_index)
    _apply_room_layout_change(
        app, room, layout, f"Fila {row_letter(row_index)} quitada · {room['nombre']}"
    )


# Redibuja el mapa de asientos y sincroniza selección, métricas y botones.
def render_room(app):
    for child in app["seat_grid"].winfo_children():
        child.destroy()
    layout_room = get_room(app["store"], app["active_room_id"]) if app["active_room_id"] else None
    room = get_room_view(app)
    funcion = get_selected_function(app, room)
    if layout_room is None:
        app["capacity_label"].configure(text="Sin sala")
        app["map_subtitle"].configure(text="Agrega una sala para administrar sus asientos.")
        app["dimensions_badge"].configure(text="SIN SALA")
        app["selection_summary"].configure(text="No hay una sala seleccionada.", fg=COLORS["muted"])
        app["reserve_button"].configure(state="disabled")
        app["clear_selection_button"].configure(state="disabled")
        if "clear_room_button" in app:
            app["clear_room_button"].configure(state="disabled")
        update_metrics(app, 0, 0, 0)
        draw_poster(app)
        draw_availability(app)
        return

    filas_config = layout_room.get("filas_config") or []
    # La distribución es física y queda fija cuando la sala ya tiene funciones.
    layout_locked = layout_room["tiene_funciones"]
    seat_counts = [int(row["asientos"]) for row in filas_config]
    total = int(layout_room.get("total_asientos") or sum(seat_counts))
    reservas = (room or {}).get("reservas", {}) if funcion else {}
    # keep selection only for seats that are still valid and free in current function
    valid_selected = set()
    for row, seat in list(app.get("selected_seats", set())):
        if row < len(seat_counts) and seat < seat_counts[row]:
            if f"{row}_{seat}" not in reservas:
                valid_selected.add((row, seat))
    app["selected_seats"] = valid_selected
    occupied = len(reservas)
    selected = len(app["selected_seats"])
    available = total - occupied if funcion else total
    formato = "Formato estándar" if len(set(seat_counts)) <= 1 else "Formato variable"
    app["capacity_label"].configure(text=f"{total} asientos  ·  {formato}")
    if funcion:
        subtitle = (
            f"{layout_room['nombre']}  ·  {funcion.get('pelicula', '')}  ·  "
            f"{funcion.get('fecha', '')} "
            f"{funcion.get('hora_inicio', '')}-{funcion.get('hora_fin', '')}  ·  "
            "La distribución no se puede cambiar mientras haya funciones creadas"
        )
    else:
        if layout_locked:
            subtitle = (
                f"{layout_room['nombre']}  ·  La distribución está bloqueada porque "
                "esta sala ya tiene funciones creadas."
            )
        else:
            subtitle = (
                f"{layout_room['nombre']}  ·  Sin función seleccionada. "
                "Crea o selecciona una función en la pestaña Funciones para gestionar reservas."
            )
    app["map_subtitle"].configure(text=subtitle)
    if seat_counts and len(set(seat_counts)) == 1:
        badge = f"{len(seat_counts)} FILAS  ·  {seat_counts[0]} ASIENTOS"
    elif seat_counts:
        badge = f"{len(seat_counts)} FILAS  ·  {min(seat_counts)}-{max(seat_counts)} ASIENTOS"
    else:
        badge = "SIN FILAS"
    app["dimensions_badge"].configure(text=badge)
    update_metrics(
        app,
        available if funcion else total,
        selected if funcion else 0,
        occupied if funcion else 0,
    )
    draw_poster(app)

    max_columns = max(seat_counts) if seat_counts else 0
    label(app, app["seat_grid"], "", size=7, color=COLORS["muted"]).grid(
        row=0, column=0, padx=(0, 8)
    )
    for column in range(max_columns):
        label(app, app["seat_grid"], str(column + 1), size=7, color=COLORS["muted"]).grid(
            row=0, column=column + 1, padx=4, pady=(0, 8)
        )
    label(app, app["seat_grid"], "AJUSTES", size=7, color=COLORS["muted"]).grid(
        row=0, column=max_columns + 1, padx=(10, 4), pady=(0, 8), sticky="w"
    )
    app["seat_buttons"] = {}
    for row_index, row_info in enumerate(filas_config):
        row_seats = int(row_info["asientos"])
        offset = (max_columns - row_seats) // 2
        label(
            app,
            app["seat_grid"],
            row_letter(row_index),
            size=8,
            color=COLORS["muted"],
        ).grid(row=row_index + 1, column=0, padx=(0, 8), pady=4, sticky="e")
        for seat in range(row_seats):
            position = f"{row_index}_{seat}"
            reservation = reservas.get(position)
            is_selected = (
                funcion is not None
                and (row_index, seat) in app["selected_seats"]
                and not reservation
            )
            if reservation:
                color = OCCUPIED_COLOR
                foreground = "#ff8aa8"
            elif is_selected:
                color = SELECTED_COLOR
                foreground = "#a9c5ff"
            else:
                color = FREE_COLOR
                foreground = "#78e4c4"
            can_book = bool(
                layout_room["habilitada"]
                and (funcion is None or funcion["estado"] == "PROGRAMADA")
            )
            seat_button = tk.Button(
                app["seat_grid"],
                text=str(seat + 1),
                width=4,
                padx=2,
                pady=5,
                relief="flat",
                borderwidth=0,
                background=color,
                foreground=foreground,
                activebackground=color,
                activeforeground="white",
                font=("Segoe UI", 8, "bold"),
                cursor="hand2",
                command=lambda r=row_index, s=seat: on_seat_click(app, r, s),
                state="normal" if reservation or can_book else "disabled",
            )
            seat_button.grid(row=row_index + 1, column=offset + seat + 1, padx=3, pady=3)
            app["seat_buttons"][row_index, seat] = seat_button

        controls = tk.Frame(app["seat_grid"], bg=COLORS["surface"])
        controls.grid(row=row_index + 1, column=max_columns + 1, padx=(10, 4), pady=3, sticky="w")
        for text, command, bg, fg in (
            (
                "-",
                lambda r=row_index: remove_seat_from_row(app, r),
                COLORS["surface_alt"],
                COLORS["text"],
            ),
            (
                "+",
                lambda r=row_index: add_seat_to_row(app, r),
                COLORS["surface_alt"],
                COLORS["text"],
            ),
            (
                "Quitar fila",
                lambda r=row_index: remove_row(app, r),
                "#3a1f2a",
                "#ff8aa8",
            ),
        ):
            tk.Button(
                controls,
                text=text,
                command=command,
                relief="flat",
                borderwidth=0,
                padx=8 if text != "Quitar fila" else 10,
                pady=4,
                background=bg,
                foreground=fg,
                activebackground=COLORS["border"],
                activeforeground="white",
                font=("Segoe UI", 8, "bold"),
                cursor="hand2",
                state="disabled" if layout_locked else "normal",
            ).pack(side="left", padx=2)

    add_row = tk.Button(
        app["seat_grid"],
        text="+ Agregar fila",
        command=lambda: add_row_end(app),
        relief="flat",
        borderwidth=0,
        padx=12,
        pady=6,
        background=COLORS["surface_alt"],
        foreground=COLORS["green"],
        activebackground=COLORS["border"],
        activeforeground="white",
        font=("Segoe UI", 9, "bold"),
        cursor="hand2",
        state="disabled" if layout_locked else "normal",
    )
    add_row.grid(
        row=len(filas_config) + 1,
        column=1,
        columnspan=max(2, max_columns),
        pady=(14, 4),
        sticky="w",
    )

    if funcion:
        summary = (
            f"{selected} asiento(s) seleccionado(s)  ·  "
            "se pedirá un número de entrada distinto para cada uno"
            if selected
            else "Selecciona uno o varios asientos disponibles"
        )
        summary_color = COLORS["blue"] if selected else COLORS["muted"]
    else:
        summary = "Selecciona o crea una función en Funciones para gestionar reservas."
        summary_color = COLORS["muted"]
    app["selection_summary"].configure(text=summary, fg=summary_color)
    app["reserve_button"].configure(
        state=(
            "normal"
            if (
                funcion
                and funcion["estado"] == "PROGRAMADA"
                and selected
                and layout_room["habilitada"]
            )
            else "disabled"
        )
    )
    app["clear_selection_button"].configure(state="normal" if selected else "disabled")
    if "clear_room_button" in app:
        app["clear_room_button"].configure(
            state="normal" if (funcion and occupied > 0) else "disabled"
        )
    app["seat_grid"].update_idletasks()
    update_scroll_region(app)
    draw_availability(app)


# Actualiza los contadores de asientos libres, elegidos y ocupados.
def update_metrics(app, available, selected, occupied):
    app["available_metric"].configure(text=f"{available:02d}")
    app["selected_metric"].configure(text=f"{selected:02d}")
    app["occupied_metric"].configure(text=f"{occupied:02d}")


# Abre una reserva ocupada o alterna la selección de un asiento libre.
def on_seat_click(app, row, seat):
    room = get_room_view(app)
    funcion = get_selected_function(app, room)
    if room is None:
        return
    if not funcion:
        messagebox.showinfo(
            "Selecciona una función",
            "Crea o selecciona una función en la pestaña Funciones para gestionar reservas.",
            parent=app["root"],
        )
        return
    position = f"{row}_{seat}"
    reservation = room["reservas"].get(position)
    if reservation:
        show_reservation(app, room, position, row, seat, reservation)
        return
    if not room["habilitada"]:
        messagebox.showinfo(
            "Sala deshabilitada",
            "No se pueden crear reservas nuevas mientras la sala esté deshabilitada.",
            parent=app["root"],
        )
        return
    if funcion["estado"] != "PROGRAMADA":
        messagebox.showinfo(
            "Función no disponible",
            "Solo se pueden crear reservas en funciones programadas.",
            parent=app["root"],
        )
        return
    coordinate = (row, seat)
    if coordinate in app["selected_seats"]:
        app["selected_seats"].remove(coordinate)
    else:
        app["selected_seats"].add(coordinate)
    render_room(app)


# Deselecciona todos los asientos marcados y vuelve a dibujar el mapa.
def clear_selection(app):
    app["selected_seats"].clear()
    render_room(app)


# Confirma y libera todas las reservas de la función activa.
def clear_room_reservations_action(app):
    room = get_room_view(app)
    funcion = get_selected_function(app, room)
    if room is None or not funcion:
        messagebox.showinfo(
            "Limpiar función",
            "Selecciona una función para limpiar sus reservas.",
            parent=app["root"],
        )
        return
    if not room["reservas"]:
        messagebox.showinfo(
            "Limpiar función",
            "No hay asientos ocupados en esta función.",
            parent=app["root"],
        )
        return
    confirmed = messagebox.askyesno(
        "Limpiar función",
        f"¿Deseas liberar todos los asientos ocupados de esta función?\n\n"
        f"{function_display_text(funcion)}\n{room['nombre']}",
        parent=app["root"],
    )
    if not confirmed:
        return
    try:
        cleared = clear_room_reservations(app["store"], room["id"], app["active_function_id"])
    except (OSError, ValueError) as error:
        messagebox.showerror("No se pudo limpiar la función", str(error), parent=app["root"])
        return
    app["selected_seats"].clear()
    record_activity(
        app,
        f"Función limpiada · {cleared} asiento(s) liberado(s) · {function_display_text(funcion)}",
    )
    refresh_rooms(app)


# Pide los números de entrada y guarda la reserva de los asientos elegidos.
def reserve_selected(app):
    room = get_room_view(app)
    funcion = get_selected_function(app, room)
    if room is None or not funcion or not app["selected_seats"]:
        return
    if not room["habilitada"]:
        messagebox.showinfo(
            "Sala deshabilitada",
            "No se pueden crear reservas nuevas mientras la sala esté deshabilitada.",
            parent=app["root"],
        )
        return
    if funcion["estado"] != "PROGRAMADA":
        messagebox.showinfo(
            "Función no disponible",
            "Solo se pueden crear reservas en funciones programadas.",
            parent=app["root"],
        )
        return
    selected = sorted(app["selected_seats"])
    tickets = ticket_dialog(app, selected)
    if tickets is None:
        return
    reservations = {
        f"{row}_{seat}": {"ticket": ticket, "usuario": ""} for (row, seat), ticket in tickets
    }
    try:
        set_reservations(app["store"], room["id"], app["active_function_id"], reservations)
    except (OSError, ValueError) as error:
        messagebox.showerror("Error al reservar", str(error), parent=app["root"])
        app["selected_seats"].clear()
        refresh_rooms(app)
        return
    reserved_count = len(reservations)
    labels = ", ".join(seat_label(row, seat) for row, seat in selected)
    app["selected_seats"].clear()
    record_activity(
        app,
        f"{reserved_count} asiento(s) reservado(s) · {labels} · {function_display_text(funcion)}",
    )
    refresh_rooms(app)


# Pide un número de entrada distinto para cada asiento seleccionado.
def ticket_dialog(app, selected_seats):
    dialog = tk.Toplevel(app["root"])
    dialog.title("Confirmar reserva")
    dialog.configure(bg=COLORS["background"])
    dialog.transient(app["root"])
    dialog.resizable(False, False)
    dialog.grab_set()
    width = 520
    height = min(520, 220 + 56 * len(selected_seats))
    dialog.geometry(f"{width}x{height}")
    dialog.columnconfigure(0, weight=1)
    dialog.rowconfigure(0, weight=1)
    card = card_panel(app, dialog, padding=22)
    card.grid(row=0, column=0, sticky="nsew", padx=14, pady=14)
    card.columnconfigure(0, weight=1)
    card.rowconfigure(2, weight=1)
    label(app, card, "Confirmar reserva", size=15, bold=True).grid(row=0, column=0, sticky="w")
    label(
        app,
        card,
        "Asigna un número de entrada distinto a cada asiento seleccionado.",
        size=9,
        color=COLORS["muted"],
        wraplength=430,
        justify="left",
    ).grid(row=1, column=0, sticky="w", pady=(8, 14))

    form_area = tk.Frame(card, bg=COLORS["surface"])
    form_area.grid(row=2, column=0, sticky="nsew")
    form_area.columnconfigure(0, weight=1)
    form_area.rowconfigure(0, weight=1)
    canvas = tk.Canvas(form_area, bg=COLORS["surface"], highlightthickness=0, height=220)
    scrollbar = ttk.Scrollbar(
        form_area, orient="vertical", command=canvas.yview, style="Dark.Vertical.TScrollbar"
    )
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.grid(row=0, column=0, sticky="nsew")
    if len(selected_seats) > 4:
        scrollbar.grid(row=0, column=1, sticky="ns")
    rows_frame = tk.Frame(canvas, bg=COLORS["surface"])
    window_id = canvas.create_window((0, 0), window=rows_frame, anchor="nw")
    rows_frame.columnconfigure(1, weight=1)

    entries = []
    for index, (row, seat) in enumerate(selected_seats):
        label(app, rows_frame, seat_label(row, seat), size=10, bold=True).grid(
            row=index, column=0, sticky="w", padx=(0, 12), pady=6
        )
        entry = tk.Entry(
            rows_frame,
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            relief="flat",
            font=("Segoe UI", 10),
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            highlightcolor=COLORS["purple"],
            bd=0,
        )
        entry.grid(row=index, column=1, sticky="ew", pady=6, ipady=7)
        entries.append(((row, seat), entry))

    # Mantiene el formulario desplazable cuando hay muchos asientos.
    def update_scroll(_event=None):
        canvas.configure(scrollregion=canvas.bbox("all"))
        canvas.itemconfigure(window_id, width=canvas.winfo_width())

    rows_frame.bind("<Configure>", update_scroll)
    canvas.bind("<Configure>", update_scroll)

    result = {"tickets": None}

    # Comprueba que cada asiento tenga un número de entrada único.
    def confirm():
        tickets = []
        seen = set()
        for (row, seat), entry in entries:
            ticket = entry.get().strip()
            if not ticket:
                messagebox.showwarning(
                    "Entrada obligatoria",
                    f"Escribe el número de entrada para el asiento {seat_label(row, seat)}.",
                    parent=dialog,
                )
                entry.focus_set()
                return
            if ticket in seen:
                messagebox.showwarning(
                    "Entrada duplicada",
                    (
                        f"El número de entrada '{ticket}' se repite. "
                        "Cada asiento debe tener una entrada distinta."
                    ),
                    parent=dialog,
                )
                entry.focus_set()
                return
            seen.add(ticket)
            tickets.append(((row, seat), ticket))
        result["tickets"] = tickets
        dialog.destroy()

    buttons = tk.Frame(card, bg=COLORS["surface"])
    buttons.grid(row=3, column=0, sticky="e", pady=(14, 0))
    button(app, buttons, "Cancelar", dialog.destroy).pack(side="right")
    button(app, buttons, "✓  Confirmar reserva", confirm, primary=True).pack(
        side="right", padx=(0, 8)
    )
    dialog.bind("<Return>", lambda _event: confirm())
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    if entries:
        entries[0][1].focus_set()
    app["root"].wait_window(dialog)
    return result["tickets"]


# Muestra el detalle de una reserva y permite liberar ese asiento.
def show_reservation(app, room, position, row, seat, reservation):
    dialog = tk.Toplevel(app["root"])
    dialog.title("Detalle del asiento")
    dialog.configure(bg=COLORS["background"])
    dialog.transient(app["root"])
    dialog.resizable(False, False)
    dialog.grab_set()
    funcion = get_selected_function(app, room)
    card = card_panel(app, dialog, padding=20)
    card.pack(fill="both", expand=True, padx=14, pady=14)
    label(app, card, f"Asiento {seat_label(row, seat)}", size=15, bold=True).pack(anchor="w")
    subtitle = room["nombre"]
    if funcion:
        subtitle = f"{room['nombre']}  ·  {function_display_text(funcion)}"
    label(app, card, subtitle, size=9, color=COLORS["muted"]).pack(anchor="w", pady=(3, 16))
    label(app, card, "NÚMERO DE ENTRADA", size=8, color=COLORS["muted"]).pack(anchor="w")
    label(app, card, reservation["ticket"], size=12, bold=True).pack(anchor="w", pady=(4, 18))
    actions = tk.Frame(card, bg=COLORS["surface"])
    actions.pack(fill="x")

    # Libera el asiento y refresca la sala después de guardar el cambio.
    def release():
        try:
            set_reservation(app["store"], room["id"], app["active_function_id"], position, None)
        except (OSError, ValueError) as error:
            messagebox.showerror("Error al liberar", str(error), parent=dialog)
            return
        dialog.destroy()
        record_activity(
            app,
            f"Asiento {seat_label(row, seat)} liberado · "
            f"{function_display_text(funcion) if funcion else room['nombre']}",
        )
        refresh_rooms(app)

    button(app, actions, "Cerrar", dialog.destroy).pack(side="right")
    button(app, actions, "Liberar asiento", release, danger=True).pack(side="right", padx=(0, 8))
    dialog.bind("<Escape>", lambda _event: dialog.destroy())


# Abre el detalle de la reserva seleccionada en la tabla.
def release_from_table(app, _event=None):
    selection = app["reservations_table"].selection()
    if not selection:
        return
    position = str(selection[0])
    room = get_room_view(app)
    if room is None:
        return
    reservation = room["reservas"].get(position)
    if reservation is None:
        return
    row, seat = map(int, position.split("_"))
    show_reservation(app, room, position, row, seat, reservation)


# Elimina salas vacías y permite deshabilitar o volver a habilitar las demás.
def room_lifecycle_action(app):
    room_id = app.get("active_room_id")
    room = get_room(app["store"], room_id) if room_id else None
    if room is None:
        messagebox.showinfo("Sala", "Selecciona una sala primero.", parent=app["root"])
        return

    if room["tiene_funciones"]:
        habilitada = not room["habilitada"]
        action = "habilitar" if habilitada else "deshabilitar"
        detail = (
            "La sala volverá a aceptar funciones y reservas nuevas."
            if habilitada
            else "No se podrán crear funciones ni reservas nuevas. "
            "Las funciones y reservas existentes seguirán disponibles."
        )
        if not messagebox.askyesno(
            f"{action.capitalize()} sala",
            f"¿Deseas {action} '{room['nombre']}'?\n\n{detail}",
            parent=app["root"],
        ):
            return
        try:
            update_room(app["store"], room["id"], {"habilitada": habilitada})
        except (OSError, ValueError) as error:
            messagebox.showerror("No se pudo actualizar la sala", str(error), parent=app["root"])
            return
        if not habilitada:
            app["selected_seats"].clear()
        status = "habilitada" if habilitada else "deshabilitada"
        record_activity(app, f"Sala {status} · {room['nombre']}")
        refresh_rooms(app)
        return

    if not messagebox.askyesno(
        "Eliminar sala",
        f"¿Deseas eliminar '{room['nombre']}'?\n\nEsta acción no se puede deshacer.",
        parent=app["root"],
    ):
        return
    try:
        delete_room(app["store"], room["id"])
    except (OSError, ValueError) as error:
        messagebox.showerror("No se pudo eliminar la sala", str(error), parent=app["root"])
        return
    app["active_room_id"] = None
    app["active_function_id"] = None
    app["selected_seats"].clear()
    record_activity(app, f"Sala eliminada · {room['nombre']}")
    refresh_rooms(app)


# Crea una sala con un código nuevo y la deja seleccionada.
def add_room(app):
    values = room_dialog(app, "Agregar sala")
    if values is None:
        return
    rooms = list_rooms(app["store"])
    numbers = [
        int(match.group(1)) for room in rooms if (match := re.fullmatch(r"SALA-(\d+)", room["id"]))
    ]
    room_id = f"SALA-{max(numbers, default=0) + 1}"
    room = {"id": room_id, **values}
    try:
        save_room(app["store"], room)
    except (OSError, ValueError) as error:
        messagebox.showerror("Error al agregar sala", str(error), parent=app["root"])
        return
    app["active_room_id"] = room_id
    app["active_function_id"] = None
    record_activity(app, f"Sala agregada · {values['nombre']}")
    refresh_rooms(app)


# Abre la edición de la sala activa y guarda su nueva configuración.
def edit_room(app):
    room_id = app.get("active_room_id")
    room = get_room(app["store"], room_id) if room_id else None
    if room is None:
        messagebox.showinfo(
            "Editar sala", "Primero agrega o selecciona una sala.", parent=app["root"]
        )
        return
    values = room_dialog(app, "Editar sala", room)
    if values is None:
        return
    try:
        update_room(app["store"], room["id"], values)
    except (OSError, ValueError) as error:
        messagebox.showerror("Error al editar sala", str(error), parent=app["root"])
        return
    record_activity(app, f"Configuración actualizada · {room['nombre']}")
    refresh_rooms(app)


# Muestra el formulario para crear o ajustar una sala y sus filas.
def room_dialog(app, title, room=None):
    layout_locked = bool(room and room.get("tiene_funciones"))
    dialog = tk.Toplevel(app["root"])
    dialog.title(title)
    dialog.configure(bg=COLORS["background"])
    dialog.transient(app["root"])
    dialog.resizable(True, True)
    dialog.grab_set()
    dialog.geometry("560x460")

    frame = ttk.Frame(dialog, padding=16)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(2, weight=1)

    ttk.Label(frame, text="Nombre de la sala").grid(row=0, column=0, sticky="w", pady=(0, 4))
    name_entry = ttk.Entry(frame)
    name_entry.grid(row=1, column=0, sticky="ew", pady=(0, 12))
    name_entry.insert(0, room["nombre"] if room else "")

    editor = ttk.LabelFrame(
        frame,
        text=(
            "Distribución bloqueada: la sala ya tiene funciones"
            if layout_locked
            else "Distribución de asientos (compartida por todas las funciones)"
        ),
    )
    editor.grid(row=2, column=0, sticky="nsew")
    editor.columnconfigure(0, weight=1)
    editor.rowconfigure(0, weight=1)

    columns = ("fila", "asientos")
    tree = ttk.Treeview(editor, columns=columns, show="headings", height=10, style="Dark.Treeview")
    tree.heading("fila", text="FILA")
    tree.heading("asientos", text="ASIENTOS")
    tree.column("fila", width=140, anchor="w")
    tree.column("asientos", width=140, anchor="w")
    tree.grid(row=0, column=0, sticky="nsew", padx=(10, 0), pady=10)
    scroll = ttk.Scrollbar(
        editor, orient="vertical", command=tree.yview, style="Dark.Vertical.TScrollbar"
    )
    scroll.grid(row=0, column=1, sticky="ns", pady=10, padx=(0, 10))
    tree.configure(yscrollcommand=scroll.set)

    controls = ttk.Frame(editor)
    controls.grid(row=1, column=0, columnspan=2, sticky="ew", padx=10, pady=(0, 10))
    ttk.Label(controls, text="Asientos de la fila (1-30):").pack(side="left")
    seats_var = tk.StringVar(value="8")
    seats_spin = tk.Spinbox(
        controls,
        from_=1,
        to=MAX_ASIENTOS_POR_FILA,
        width=6,
        textvariable=seats_var,
        state="disabled" if layout_locked else "normal",
    )
    seats_spin.pack(side="left", padx=(8, 12))

    row_state = {"rows": []}

    # Redibuja la tabla con las filas que están en edición.
    def refresh_tree():
        for item in tree.get_children():
            tree.delete(item)
        for index, row in enumerate(row_state["rows"]):
            tree.insert(
                "",
                tk.END,
                iid=str(index),
                values=(row_letter(index), row["asientos"]),
            )

    # Lee el número de asientos y descarta valores fuera del rango permitido.
    def read_seats():
        try:
            value = int(seats_var.get().strip())
        except ValueError:
            return None
        if not 1 <= value <= MAX_ASIENTOS_POR_FILA:
            return None
        return value

    # Añade una fila nueva con la cantidad indicada en el control.
    def add_row():
        if len(row_state["rows"]) >= MAX_FILAS:
            messagebox.showwarning(
                "Límite de filas",
                f"La sala permite como máximo {MAX_FILAS} filas.",
                parent=dialog,
            )
            return
        seats = read_seats()
        if seats is None:
            messagebox.showwarning(
                "Valor inválido",
                "Ingresa una cantidad de asientos entre 1 y 30.",
                parent=dialog,
            )
            return
        row_state["rows"].append({"id_fila": None, "asientos": seats})
        refresh_tree()
        tree.selection_set(str(len(row_state["rows"]) - 1))

    # Cambia la cantidad de asientos en la fila que está seleccionada.
    def change_row():
        selection = tree.selection()
        if not selection:
            messagebox.showinfo(
                "Selecciona una fila", "Elige la fila que deseas cambiar.", parent=dialog
            )
            return
        seats = read_seats()
        if seats is None:
            messagebox.showwarning(
                "Valor inválido",
                "Ingresa una cantidad de asientos entre 1 y 30.",
                parent=dialog,
            )
            return
        index = int(selection[0])
        row_state["rows"][index]["asientos"] = seats
        refresh_tree()
        tree.selection_set(str(index))

    # Quita de la configuración la fila elegida en la tabla.
    def remove_row_selected():
        selection = tree.selection()
        if not selection:
            messagebox.showinfo(
                "Selecciona una fila", "Elige la fila que deseas quitar.", parent=dialog
            )
            return
        index = int(selection[0])
        row_state["rows"].pop(index)
        refresh_tree()

    buttons = ttk.Frame(editor)
    buttons.grid(row=2, column=0, columnspan=2, sticky="ew", padx=10, pady=(0, 10))
    ttk.Button(
        buttons,
        text="Agregar fila al final",
        command=add_row,
        state="disabled" if layout_locked else "normal",
    ).pack(side="left", padx=(0, 6))
    ttk.Button(
        buttons,
        text="Cambiar asientos",
        command=change_row,
        state="disabled" if layout_locked else "normal",
    ).pack(side="left", padx=6)
    ttk.Button(
        buttons,
        text="Quitar fila seleccionada",
        command=remove_row_selected,
        state="disabled" if layout_locked else "normal",
    ).pack(side="left", padx=6)

    initial_rows = (
        [{"id_fila": r["id_fila"], "asientos": int(r["asientos"])} for r in room["filas_config"]]
        if room and room.get("filas_config")
        else [{"id_fila": None, "asientos": 8} for _ in range(5)]
    )
    row_state["rows"] = initial_rows
    refresh_tree()

    result = {"value": None}

    # Comprueba el nombre y la distribución antes de cerrar el formulario.
    def submit():
        name = name_entry.get().strip()
        if not name:
            messagebox.showwarning(
                "Datos obligatorios",
                "El nombre de la sala es obligatorio.",
                parent=dialog,
            )
            return
        if not row_state["rows"]:
            messagebox.showwarning(
                "Configuración inválida",
                "La sala debe tener al menos una fila.",
                parent=dialog,
            )
            return
        result["value"] = {
            "nombre": name,
            "filas_config": [dict(row) for row in row_state["rows"]],
        }
        dialog.destroy()

    footer = ttk.Frame(frame)
    footer.grid(row=3, column=0, sticky="e", pady=(12, 0))
    ttk.Button(footer, text="Cancelar", command=dialog.destroy).pack(side="left", padx=4)
    ttk.Button(footer, text="Guardar", command=submit).pack(side="left", padx=4)
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    name_entry.focus_set()
    app["root"].wait_window(dialog)
    return result["value"]


# Inicia Tkinter y mantiene abierta la aplicación mientras se usa.
def main():
    root = tk.Tk()
    app = create_app(root)
    if not app["closed"]:
        root.mainloop()
