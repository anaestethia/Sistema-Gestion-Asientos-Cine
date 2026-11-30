# Sistema de Gestión y Reserva de Cine

Aplicación de escritorio multiplataforma para administrar salas de cine, películas, funciones y reservas de asientos. Está desarrollada en Python con Tkinter y SQLite. La interfaz organiza sus pantallas en **Asientos**, **Reservas**, **Funciones** y **Actividad**.

La aplicación está implementada con programación estructurada: el código propio se organiza en funciones y el estado se comparte explícitamente mediante diccionarios. No define clases ni usa herencia. Tkinter, que proporciona la interfaz gráfica, sí expone widgets como objetos; la aplicación los usa para construir ventanas y controles, pero no crea clases propias.

## Funcionalidades

### Salas

- Crear salas con un nombre y una distribución de asientos configurable.
- Definir cuántas filas tiene cada sala y cuántos asientos hay en cada fila. Las filas pueden tener distintos tamaños; por ejemplo, 3 filas de 20 asientos y 4 filas de 30.
- Ver el mapa de asientos centrado, con filas identificadas por letras y asientos numerados.
- Editar el nombre y la distribución de una sala mientras todavía no tenga funciones.
- Eliminar una sala que aún no tenga funciones.
- Deshabilitar una sala que tenga funciones, conservando su historial, y volver a habilitarla cuando corresponda.

### Películas y funciones

- Mantener un catálogo de películas desde **Administrar películas**.
- Crear funciones seleccionando una película del catálogo, una sala y un horario.
- Consultar las funciones por sala y seleccionar cuál se quiere gestionar.
- Reprogramar una función programada sin cambiar su película ni su sala.
- Consultar el estado de cada función y reconocer las funciones canceladas o reemplazadas.

### Asientos y reservas

- Gestionar un mapa de asientos independiente para cada función.
- Reservar uno o varios asientos disponibles y asignar un número de entrada diferente a cada asiento.
- Consultar las reservas por ubicación (por ejemplo, `A5`) y número de entrada.
- Liberar reservas individuales o limpiar todas las reservas de la función seleccionada.
- Consultar y liberar las reservas existentes de una sala deshabilitada.

## Reglas de funcionamiento

### Salas y distribución

- Una sala admite entre **1 y 30 filas**, con entre **1 y 30 asientos por fila**.
- Mientras una sala no tenga funciones, se puede cambiar su distribución: agregar o quitar filas, y agregar o quitar asientos por fila.
- En cuanto se crea una función, la distribución queda fija porque la comparten todas las funciones de esa sala. Para modificarla, hay que eliminar primero todas las funciones asociadas, sujeto a las reglas para eliminar funciones.
- Una sala sin funciones se puede eliminar. Una sala con funciones no se elimina: se deshabilita para conservar el historial.
- Una sala deshabilitada no admite nuevas funciones ni nuevas reservas. Sus funciones siguen disponibles para consulta, se pueden liberar sus reservas existentes y la sala se puede volver a habilitar.

### Películas

- Para crear una función hay que elegir una película existente del catálogo; no se aceptan títulos escritos libremente en el formulario de funciones.
- Desde **Administrar películas** se pueden agregar películas.
- Una película se puede editar o eliminar solo si ninguna función la tiene asociada. Esto también protege el historial de funciones canceladas o reprogramadas.
- La película se define por función, no por sala.

### Funciones y reprogramación

- Una función nueva queda en estado `PROGRAMADA`.
- Las funciones existentes no se editan directamente: solo se pueden reprogramar las que siguen programadas y pertenecen a una sala habilitada.
- Reprogramar crea una **nueva función** con la misma sala y película, pero con la nueva fecha y horario. La función original pasa a `CANCELADA` y queda vinculada a su reemplazo.
- Las reservas y sus números de entrada se trasladan a la nueva función. La original queda sin reservas y sus asientos vuelven a estar disponibles.
- La función nueva aparece como reprogramada y la original como reemplazada en el listado.
- No se puede crear una reserva en una función cancelada o finalizada.
- Una función con reservas ocupadas no se puede eliminar. Primero hay que liberar sus reservas.
- Una función que ya fue reemplazada tampoco se puede eliminar, para conservar el vínculo y el historial de reprogramación.

### Reservas

- Cada asiento ocupado tiene un número de entrada obligatorio y único dentro de esa función.
- Los asientos reservados en una función no ocupan el mismo asiento en otras funciones de la sala.
- Las ubicaciones de asientos deben estar dentro de la distribución configurada para la sala.
- Se pueden liberar reservas individuales o todas las reservas de la función seleccionada.

## Requisitos

- Python **3.10 o posterior**.
- Tkinter. Suele venir incluido con Python en Windows y macOS. En Linux puede instalarse como paquete del sistema.
- No se requieren paquetes de terceros para ejecutar la aplicación desde el código fuente. Pytest y Ruff son opcionales y se usan para desarrollo y pruebas.

## Instalación y ejecución

### Linux Mint 22.3 y otras distribuciones basadas en Ubuntu

Desde una terminal, instala Python, el soporte para entornos virtuales y Tkinter si aún no están disponibles:

```bash
sudo apt update
sudo apt install python3 python3-venv python3-tk
```

Entra en la carpeta del proyecto y ejecuta:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m cine_reservas
```

Para cerrar la aplicación, cierra su ventana. Para salir del entorno virtual en la terminal:

```bash
deactivate
```

Si Tkinter no está disponible, confirma que `python3-tk` esté instalado para la misma versión de Python que usas para ejecutar el proyecto.

### Windows

Con Python 3 instalado, abre PowerShell en la carpeta del proyecto:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m cine_reservas
```

También se puede iniciar la aplicación desde el código fuente haciendo doble clic en `ejecutar.bat`.

### macOS

Con Python 3 instalado, abre Terminal en la carpeta del proyecto:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m cine_reservas
```

## Primer inicio y base de datos

La primera ejecución crea automáticamente `cine_data.db` y una sala inicial llamada **Sala 1 - Principal**, con 5 filas de 8 asientos. No se crean películas ni funciones de ejemplo: agrega primero las películas desde **Administrar películas** y luego programa una función.

En modo código fuente, la base de datos se guarda en la carpeta del proyecto. En una aplicación empaquetada, se guarda junto al ejecutable. La base local se excluye de Git; conserva una copia de `cine_data.db` para respaldar los datos.

> **Importante al actualizar bases existentes:** la migración al modelo actual de funciones múltiples por sala elimina las funciones y reservas anteriores para evitar conservar datos incompatibles. Las salas y su distribución permanecen. Haz una copia de seguridad de `cine_data.db` antes de actualizar si necesitas conservar esos datos.

## Ejecutar pruebas y lint

Para instalar las herramientas opcionales de desarrollo:

```bash
python -m pip install -e ".[dev]"
```

Ejecuta las pruebas y Ruff desde la carpeta del proyecto:

```bash
python -m pytest
python -m ruff check .
```

## Crear el ejecutable de Windows

Desde PowerShell, con Python instalado, ejecuta:

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

El script instala PyInstaller en el entorno virtual y crea `dist\GestionAsientosCine.exe`. La primera compilación requiere conexión a Internet. El ejecutable puede iniciarse con doble clic; no requiere que Python esté instalado en el equipo de destino.

## Datos y esquema

La persistencia se maneja con SQLite y claves foráneas. Las tablas principales son:

- `salas`: código, nombre y estado habilitada/deshabilitada.
- `filas`: filas que pertenecen a una sala.
- `asientos`: asientos numerados que pertenecen a una fila.
- `peliculas`: títulos disponibles para programar funciones.
- `funciones`: fecha, horario, estado, sala, película y, cuando corresponda, vínculo con la función original.
- `funcion_asientos`: estado y número de entrada de cada asiento en cada función.

La distribución física se guarda en `filas` y `asientos` y es compartida por las funciones de la sala. El estado de ocupación se guarda por separado en `funcion_asientos` para cada función.

## Estructura del proyecto

```text
.
├── .github/workflows/ci.yml
├── build.ps1
├── ejecutar.bat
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

- `src/cine_reservas/app.py`: ventanas, vistas, formularios e interacción con el usuario.
- `src/cine_reservas/data_store.py`: persistencia SQLite, validaciones y reglas de salas, películas, funciones y reservas.
- `tests/test_data_store.py`: pruebas de las reglas y operaciones de almacenamiento.
- `pyproject.toml`: metadatos del proyecto, dependencias opcionales y configuración de herramientas.
