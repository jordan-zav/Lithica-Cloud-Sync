<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="lithica_drive_sync/app_logo_dark.png">
    <img src="lithica_drive_sync/app_logo.png" alt="Lithica Cloud Sync" width="340">
  </picture>
</p>

<p align="center">
  <b>Tus datos de campo de Lithica Explorer y Lithica Mapper, desde Google Drive, en QGIS.</b><br>
  <i>QGIS plugin that opens Lithica field projects stored in Google Drive (read-only).</i>
</p>

<p align="center">
  <a href="https://github.com/jordan-zav/Lithica-Cloud-Sync/releases/latest">Descargar</a> ·
  <a href="#instalación">Instalación</a> ·
  <a href="#uso">Uso</a> ·
  <a href="CHANGELOG.md">Cambios</a> ·
  <a href="https://gisgeo.dev/portfolio/lithica-cloud-sync/">Web</a>
</p>

# Lithica Cloud Sync para QGIS

La versión 2.1.0 muestra los proyectos de ambas aplicaciones con nombre, fecha, tamaño y estado, los descarga con progreso y cancelación, conserva copias que se abren sin conexión y ordena fotos, videos y audios por estación. Funciona con QGIS 3 (desde 3.34) y QGIS 4.

## Compatibilidad

- Lithica Explorer con esquema lithica.drive.sync.v1 y observations.gpkg.
- Lithica Mapper con esquema lithica.drive.sync.v2 y map.gpkg.
- QGIS 3 (desde 3.34) o QGIS 4.
- Windows, Linux y macOS con acceso a Google Drive mediante OAuth 2.0.

## Funciones principales

- Conexión segura con Google Drive usando el permiso de solo lectura drive.readonly. La lógica del plugin busca respaldos dentro de las carpetas Lithica Explorer y Lithica Mapper; el alcance OAuth autoriza lectura de Drive y no se limita técnicamente a archivos creados por el plugin.
- Detección de las carpetas Lithica Explorer y Lithica Mapper en Mi unidad.
- Identificación visible del producto de origen en la lista de proyectos.
- Inventario agrupado de Drive y búsqueda local rápida, tolerante a mayúsculas y tildes.
- Descarga y validación segura de los archivos ZIP.
- Apertura automática de todas las capas disponibles en el GeoPackage.
- Grupos separados para Explorer y Mapper dentro del árbol de capas de QGIS.
- Copias locales que se abren sin conexión, lista de recientes y detección de versiones nuevas en Drive. Un archivo idéntico no se descarga otra vez.
- Barra de progreso con porcentaje y botón Cancelar. Una descarga cancelada o fallida conserva la copia anterior.
- Zoom automático al proyecto, desactivable, y diagnóstico de la sesión en Configuración.
- Interfaz en español o inglés según el idioma de QGIS, con selector manual.
- Detección de ZIP con nombre de proyecto (por ejemplo, Estación 1.zip), además del formato antiguo. La identidad y el producto se validan contra el manifiesto descargado; no es necesario renombrar archivos en Drive.
- Restauración en memoria de texturas SVG embebidas para versiones de QGIS que muestran interrogaciones al renderizar el formato hexadecimal del estilo. El GeoPackage descargado se conserva intacto.
- Visor del material del respaldo: estaciones, fichas de adquisición, notas y adjuntos, con búsqueda y vista previa de fotos originales o rotuladas.

## Instalación

1. Descarga el ZIP de la [última versión](https://github.com/jordan-zav/Lithica-Cloud-Sync/releases/latest).
2. En QGIS abre Complementos, Administrar e instalar complementos, Instalar a partir de ZIP, y elige el archivo.
3. Abre el panel Lithica Cloud Sync.

Para conectar Google Drive hace falta el archivo oauth_client.json (cliente OAuth de tipo aplicación de escritorio) dentro de la carpeta lithica_drive_sync del perfil de QGIS. El ZIP publicado en GitHub no lo incluye. Una instalación que ya lo tenía lo conserva al actualizar.

## Uso

1. Pulsa Conectar y autoriza tu cuenta de Google Drive. El panel muestra la cuenta activa.
2. Pulsa Actualizar lista.
3. Filtra por nombre o por producto. El selector de origen alterna entre Google Drive, En esta computadora y Proyectos recientes.
4. Selecciona un proyecto y pulsa Descargar y abrir. El botón cambia a Abrir copia local si ya tienes la misma versión, o a Actualizar y abrir si Drive tiene una más reciente.
5. Las capas aparecen bajo el grupo Lithica Explorer o Lithica Mapper.
6. El panel resume SRC, capas, fotografías y adjuntos del último proyecto abierto. Pulsa Ver datos de adquisición y adjuntos para consultarlos.
7. Elige una estación: sus fotos, videos y audios aparecen arriba y los datos tomados en el punto debajo. Las fotos se amplían con zoom; videos y audios se abren en un reproductor o, si el equipo no admite el formato, en la aplicación predeterminada.

El nombre real de un proyecto puede no estar disponible hasta descargarlo; mientras tanto se muestra una referencia corta. Para actualizar un proyecto, retira primero sus capas del mapa.

### Copias locales y caché

Las copias se guardan en la carpeta del complemento dentro del perfil de QGIS y se pueden abrir sin conexión. Limpiar caché, en Configuración, pide confirmación, quita del mapa las capas de las copias y borra todo lo descargado; los archivos de Google Drive no se tocan. Las ediciones hechas sobre una copia local se pierden al actualizarla o borrarla, y nunca se envían a las apps.

El visor de material no modifica las observaciones. Los archivos que no se incluyeron en el respaldo no se pueden recuperar. En respaldos de Mapper sin observations.json se muestra la información del proyecto y los archivos incluidos.

## Sistemas de coordenadas

El respaldo guarda el SRC del proyecto en manifest.json y cada capa declara su SRC propio dentro del GeoPackage. Pueden ser diferentes: por ejemplo, el proyecto puede usar UTM 18S y sus capas guardar coordenadas WGS 84 en grados. El plugin conserva el SRC y las coordenadas de cada capa; QGIS transforma su representación en el mapa.

Al importar en un mapa vacío, el plugin aplica el SRC válido declarado para el proyecto Lithica. Si el mapa ya tiene capas, conserva su SRC actual. El panel muestra el SRC de Lithica, el del mapa QGIS y los de las capas, y ofrece Usar SRC del proyecto en el mapa para cambiar la representación explícitamente.

También se consultan las definiciones personalizadas del manifiesto o del registro de SRC del GeoPackage. Una capa espacial sin SRC definido se rechaza antes de cambiar las capas del mapa. Los proyectos se distinguen por producto e identificador, aunque tengan el mismo nombre; reimportar un proyecto renombrado reemplaza su grupo y conserva las capas ajenas del usuario.

La importación automática también coloca los ráster de Mapper con georreferenciación proyectiva de cuatro puntos y los rectángulos, incluidos los definidos con perspectiva en la imagen. Se utiliza la imagen renderizada incluida en el respaldo y se genera una copia GeoTIFF con su SRC, transparencia y visibilidad. Los archivos originales permanecen intactos. La preparación se realiza en la tarea de descarga y utiliza una caché con bloqueo por imagen para evitar conflictos entre procesos.

La georreferenciación por malla poligonal todavía no se importa automáticamente. Tampoco se colocan imágenes con controles singulares, SRC indefinido, dimensiones inconsistentes o superiores al límite de 40 millones de píxeles de entrada/salida. El panel y la barra de mensajes indican los registros que quedaron pendientes; sus archivos se conservan disponibles en el visor.

## Seguridad

El plugin no incluye credenciales privadas ni cuentas de servicio. La autorización se realiza mediante OAuth 2.0. La sesión se conserva hasta pulsar Desconectar: en Windows se guarda cifrada para el usuario del equipo, sin contraseña maestra; en otros sistemas se usa la base de autenticación de QGIS.

Los archivos descargados se validan antes de extraerse. Se rechazan rutas inseguras, enlaces simbólicos, esquemas desconocidos y archivos que excedan los límites configurados.

## Desarrollo

| Ruta | Contenido |
| --- | --- |
| lithica_drive_sync/ | Código del complemento |
| tests/ | Pruebas unitarias |
| tests_qgis/ | Comprobaciones dentro de QGIS con datos sintéticos |
| scripts/, .build-support/ y lanzadores .bat | Herramientas de desarrollo en Windows |
| docs/ | Registros fechados |

Pruebas unitarias: python -m pytest tests. Comprobaciones de QGIS, con perfil aislado:

    python-qgis tests_qgis/run_isolated.py <carpeta-temporal> test_cloud_panel_runtime.py

[Estado actual, operación y límites](ESTADO_ACTUAL.md) · [Inventario de guías y registros](DOCUMENTACION.md)

## Licencia

GNU General Public License versión 3 o posterior (GPL-3.0-or-later) desde la versión 2.0.4; texto completo en [LICENSE](LICENSE). Las versiones anteriores conservan la licencia con la que se publicaron.

## Soporte

Desarrollado por [GisGeo Dev](https://gisgeo.dev). Consultas y errores en el [seguimiento de incidencias](https://github.com/jordan-zav/Lithica-Cloud-Sync/issues).
