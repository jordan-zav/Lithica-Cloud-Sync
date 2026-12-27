# Lithica Cloud Sync para QGIS

Lithica Cloud Sync conecta QGIS con los proyectos sincronizados por Lithica Explorer y Lithica Mapper en Google Drive.

La versión 2.0.4 detecta proyectos de ambas aplicaciones, crea un inventario eficiente con los metadatos de Google Drive y permite buscar localmente sin hacer solicitudes por cada proyecto o pulsación.


## ⚖️ Licencia

A partir de la versión 2.0.4, este proyecto se distribuye exclusivamente bajo la **GNU General Public License versión 3 o posterior** (`GPL-3.0-or-later`). Puedes usarlo, estudiarlo, modificarlo y distribuirlo, incluso con fines comerciales, respetando los términos de la GPL.

Consulta el texto completo en [LICENSE](LICENSE). Las versiones anteriores conservan la licencia bajo la cual fueron publicadas.

---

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
- Caché local reemplazable para actualizar proyectos descargados.
- Detección de ZIP con nombre de proyecto (por ejemplo, Estación 1.zip), además del formato antiguo. La identidad y el producto se validan contra el manifiesto descargado; no es necesario renombrar archivos en Drive.
- Restauración en memoria de texturas SVG embebidas para versiones de QGIS que muestran interrogaciones al renderizar el formato hexadecimal del estilo. El GeoPackage descargado se conserva intacto.
- Visor del material del respaldo: estaciones, fichas de adquisición, notas y adjuntos, con búsqueda y vista previa de fotos originales o rotuladas.

## Instalación

1. Obtén un ZIP instalable del plugin desde un release verificado, si está disponible, o prepáralo con EMPAQUETAR_LITHICA_CLOUD_SYNC.bat. La versión del código no garantiza que exista un adjunto de release.
2. Abre QGIS.
3. Ve a Complementos y luego a Administrar e instalar complementos.
4. Selecciona Instalar a partir de ZIP.
5. Elige el archivo descargado y confirma la instalación.
6. Abre el panel Lithica Cloud Sync.

## Uso

1. Pulsa Conectar y autoriza tu cuenta de Google Drive.
2. Pulsa Actualizar lista.
3. Escribe en el buscador para filtrar localmente el inventario, si lo necesitas.
4. Selecciona un proyecto identificado como Explorer o Mapper.
5. Pulsa Descargar y abrir.
6. Las capas aparecerán bajo el grupo correspondiente en QGIS.
7. En Material del proyecto, pulsa Ver datos de adquisición y adjuntos. El nombre mostrado identifica el último proyecto descargado en esta sesión, aunque cambies la selección de Drive.
8. Selecciona una estación para consultar sus campos y despliega sus adjuntos para ver fotos originales o rotuladas. Haz clic en una foto para ampliarla con zoom. Los videos y audios se abren en un reproductor con pausa, avance y volumen; si el formato no es compatible con el equipo, puedes abrirlo en la aplicación predeterminada.
9. Fotos, videos y audios reúne el material audiovisual del proyecto, con iconos diferentes y grupos por tipo. Otros archivos contiene documentos, tablas, GeoPackage y los demás archivos incluidos, sin duplicar allí el material audiovisual.

El visor consulta la copia descargada y funciona sin nuevas consultas a Drive durante esa sesión. No modifica las observaciones ni envía ediciones a las apps. Los archivos ausentes se indican como no disponibles; los mapas o imágenes que no se incluyeron en el respaldo no pueden recuperarse desde el visor. En respaldos de Mapper sin observaciones.json se muestra la información del proyecto y los archivos incluidos.

## Sistemas de coordenadas

El respaldo guarda el SRC del proyecto en manifest.json y cada capa declara su SRC propio dentro del GeoPackage. Pueden ser diferentes: por ejemplo, el proyecto puede usar UTM 18S y sus capas guardar coordenadas WGS 84 en grados. El plugin conserva el SRC y las coordenadas de cada capa; QGIS transforma su representación en el mapa.

Al importar en un mapa vacío, el plugin aplica el SRC válido declarado para el proyecto Lithica. Si el mapa ya tiene capas, conserva su SRC actual. El panel muestra el SRC de Lithica, el del mapa QGIS y los de las capas, y ofrece Usar SRC del proyecto en el mapa para cambiar la representación explícitamente.

También se consultan las definiciones personalizadas del manifiesto o del registro de SRC del GeoPackage. Una capa espacial sin SRC definido se rechaza antes de cambiar las capas del mapa. Los proyectos se distinguen por producto e identificador, aunque tengan el mismo nombre; reimportar un proyecto renombrado reemplaza su grupo y conserva las capas ajenas del usuario.

La importación automática también coloca los ráster de Mapper con georreferenciación proyectiva de cuatro puntos y los rectángulos, incluidos los definidos con perspectiva en la imagen. Se utiliza la imagen renderizada incluida en el respaldo y se genera una copia GeoTIFF con su SRC, transparencia y visibilidad. Los archivos originales permanecen intactos. La preparación se realiza en la tarea de descarga y utiliza una caché con bloqueo por imagen para evitar conflictos entre procesos.

La georreferenciación por malla poligonal todavía no se importa automáticamente. Tampoco se colocan imágenes con controles singulares, SRC indefinido, dimensiones inconsistentes o superiores al límite de 40 millones de píxeles de entrada/salida. El panel y la barra de mensajes indican los registros que quedaron pendientes; sus archivos se conservan disponibles en el visor.

## Seguridad

El plugin no incluye credenciales privadas ni cuentas de servicio. La autorización se realiza mediante OAuth 2.0 y se almacena usando el sistema de autenticación de QGIS.

Los archivos descargados se validan antes de extraerse. Se rechazan rutas inseguras, enlaces simbólicos, esquemas desconocidos y archivos que excedan los límites configurados.

## Soporte

Desarrollado por [GisGeo Dev](https://gisgeo.dev).

Para consultas o errores, utiliza el [seguimiento de incidencias](https://github.com/jordan-zav/lithica-cloud-sync/issues).

## Documentación vigente

[Estado actual, operación y límites](ESTADO_ACTUAL.md) · [Inventario completo de guías y registros](DOCUMENTACION.md).

Revisión documental del 26 de octubre de 2026. Las versiones y validaciones de registros antiguos conservan su fecha; no acreditan otra publicación ni una nueva ejecución de pruebas.
