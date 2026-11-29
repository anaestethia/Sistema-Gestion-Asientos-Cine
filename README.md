# Sistema de Gestión y Reserva de Cine

Aplicación de escritorio multiplataforma, desarrollada en Python y Tkinter, para administrar salas de cine, programar funciones y gestionar reservas de asientos. Está implementada con **programación estructurada**, mediante funciones y estado explícito en diccionarios; el código de la aplicación no define clases.

## Funcionalidades

- Gestión de **salas** con distribución física configurable y compartida: cada fila puede tener una cantidad distinta de asientos (por ejemplo, 3 filas delanteras de 20 y 4 filas traseras de 30).
- Gestión de **funciones por sala** desde la pestaña **Funciones**: crear, listar, seleccionar, editar y eliminar funciones indicando película, fecha, hora de inicio y hora de fin. Cada sala puede tener múltiples funciones (incluidas futuras).
- La **película se define por función** (no hay una película fija a nivel de sala). Al seleccionar una función se muestra y gestiona su propio mapa de reservas.
- Las **reservas son independientes por función**: cada función tiene su propio estado de asientos, aunque todas comparten la distribución física de la sala.
- Mapa visual e interactivo con pantalla, filas identificadas por letras (A, B, C...) y asientos numerados (1, 2, 3...) por fila, con filas centradas para mantener la simetría.
- Edición de la distribución de la sala desde la vista previa o el diálogo de configuración: agregar/quitar asientos por fila, agregar filas al final y quitar una fila específica. Los cambios de distribución se aplican a todas las funciones de la sala.
- Selección de uno o varios asientos libres y reserva ingresando un **número de entrada distinto** para cada asiento seleccionado.
- Identificación de asientos ocupados en formato tipo cine (por ejemplo, `A5`) y visualización de esa ubicación en la sección **Reservas** junto al número de entrada.
- Consulta y liberación de reservas existentes, y acción para **limpiar todas las reservas** de la función seleccionada.
- Panel oscuro con disponibilidad en tiempo real, resumen y registro de actividad.
- Persistencia automática en SQLite (`cine_data.db`) con esquema relacional aplicado y validación de datos.

## Reglas de integridad

- Cada asiento ocupado tiene su propia entrada y el número de entrada debe ser **único** entre los asientos ocupados de la misma función.
- No se puede eliminar una función que tenga reservas ocupadas.
- No se puede modificar la distribución de la sala (quitar una fila, reducir asientos o eliminar posiciones) si el cambio afectaría asientos ocupados en **alguna** función de la sala.
- Las reservas fuera de los límites de la sala no son válidas.

## Requisitos

- Python 3.10 o posterior.
- Tkinter, incluido en las instalaciones estándar de Python para Windows y macOS. En Linux puede requerir el paquete del sistema `python3-tk`.

## Ejecutar desde el código fuente

Desde la carpeta del proyecto:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m cine_reservas
```

En Linux o macOS, activa el entorno con `source .venv/bin/activate`. También puedes iniciar la versión fuente en Windows haciendo doble clic en `ejecutar.bat`.

La aplicación no necesita paquetes de terceros para funcionar desde Python. La primera ejecución crea `cine_data.db` con una sala de ejemplo y el esquema de base de datos aplicado (sin funciones precargadas).

## Uso

- **Salas**: agrega o edita salas indicando nombre y distribución de asientos. La distribución es física y compartida por todas las funciones de la sala.
- **Funciones**: en la pestaña **Funciones** crea o edita funciones con película, fecha, hora de inicio y hora de fin (campos separados). Selecciona la función que deseas gestionar.
- **Asientos**: con una función seleccionada, elige uno o varios asientos disponibles y confirma la reserva ingresando un número de entrada distinto para cada uno. Los asientos ocupados permiten consultar o liberar la reserva.
- **Reservas**: muestra la ubicación del asiento (por ejemplo, `A5`) y su número de entrada para la función seleccionada.

## Ejecutar pruebas y lint

Instala las herramientas de desarrollo y ejecuta las validaciones:

```powershell
python -m pip install -e ".[dev]"
ruff check .
pytest
```

## Crear el ejecutable de Windows

Con Python instalado, ejecuta desde PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

El script instala PyInstaller dentro del entorno virtual y produce `dist\GestionAsientosCine.exe`. La primera compilación requiere conexión a Internet. El ejecutable no requiere que Python esté instalado en el equipo de destino.

Inicia el ejecutable haciendo doble clic o con `ejecutar.bat`.

## Datos y migración

La aplicación guarda la información en `cine_data.db` (SQLite), junto al directorio del proyecto en modo fuente o junto al ejecutable dentro de `dist`. La base de datos local se excluye de Git para no publicar datos reales. Conserva una copia de ese archivo para respaldar la información.

Al actualizar una base de datos existente a esta versión del modelo (funciones múltiples por sala), las **funciones y reservas previas no se conservan**: las salas permanecen configuradas pero sin funciones hasta que se creen nuevas.

### Esquema de base de datos (DER aplicado)

La persistencia usa SQLite con las siguientes tablas, adaptadas del modelo entidad-relación:

- `salas` (`id_sala` PK, `codigo` UNIQUE, `nombre`, `habilitada`).
- `peliculas` (`id_pelicula` PK, `titulo`).
- `filas` (`id_fila` PK, `letra`, `id_sala` FK): cada fila pertenece a una sala y define su propia cantidad de asientos.
- `asientos` (`id_asiento` PK, `numero`, `id_fila` FK).
- `funciones` (`id_funcion` PK, `fecha`, `hora_inicio`, `hora_fin`, `estado` PROGRAMADA/FINALIZADA/CANCELADA, `id_sala` FK, `id_pelicula` FK, `id_funcion_origen` FK opcional).
- `funcion_asientos` (`id_funcion` PK/FK, `id_asiento` PK/FK, `estado` DISPONIBLE/OCUPADO, `ticket`).

Cada sala mantiene su estructura física en `filas` y `asientos` (permitiendo salas no rectangulares y compartida por sus funciones), y las reservas de cada función se registran en `funcion_asientos`.

## Estructura del proyecto

```text
.
├── .github/workflows/ci.yml
├── launcher.py
├── pyproject.toml
├── src/cine_reservas/
│   ├── __init__.py
│   ├── __main__.py
│   ├── app.py
│   └── data_store.py
└── tests/
    └── test_data_store.py
```

La interfaz está organizada en funciones dentro de `app.py`. `data_store.py` contiene las funciones de validación y persistencia. El estado compartido de la interfaz y del almacenamiento se pasa explícitamente como diccionario.

## Límites de configuración

Cada sala permite entre 1 y 30 filas y entre 1 y 30 asientos por fila. La distribución no se puede reducir si existen reservas afectadas en alguna función de la sala. El número de entrada de cada reserva debe ser único dentro de la función.
