# Revisión Explorer y Mapper — 9 de noviembre de 2026

Pull con avance rápido completado; ambas apps permanecen en main, sin cambios locales. No se modificó su código, no se compilaron ni se ejecutaron pruebas Flutter en esta PC. Se conservaron los stashes anteriores.

| App | Antes | Después | Resultado de CI consultado por API |
| --- | --- | --- | --- |
| Explorer | d873b98 | 7c34fcb38e987859f997f1e90447a02f30d4873c | [Éxito](https://github.com/jordan-zav/Lithica-Explorer/actions/runs/42681848181) |
| Mapper | 01f0f0c | cfe383caf6f7bff6086c917918957b4d19cb99eb | [Éxito](https://github.com/jordan-zav/Lithica-Mapper/actions/runs/42624433678) |

Explorer recibió tres commits que solo cambian el workflow de CI. No llegaron cambios nuevos de exportación. Mapper recibió doce commits, con revisiones inmutables en Drive, snapshots, recuperación de transferencias y un nuevo editor de georreferenciación.

## Para el agente que mantiene Mapper en la laptop

Revisar estos dos casos sobre cfe383c y agregar regresiones antes de modificar datos existentes. Los hallazgos provienen del código y de una reproducción matemática mediante PyQGIS; no de una ejecución de la interfaz Flutter.

### 1. El editor rechaza georreferencias antiguas válidas con controles fuera de la imagen

En lib/src/raster/domain/raster_georeference_session.dart, el constructor normaliza legacyProjective a rectangle mediante _normalizedMode. Conserva cuatro controles iniciales, pero issue exige que todos estén dentro de la imagen y que las coordenadas formen un rectángulo con tolerancia de 0,01 m. El diálogo desactiva la confirmación cuando la sesión no es válida.

Caso real: el ráster del proyecto kn mide 3639 × 2572 y tiene cuatro controles legacyProjective en EPSG:32644:

| pixelX | pixelY | x | y |
| --- | --- | --- | --- |
| 1213.3947696590812 | 3245.1197399641082 | 399878.8884560802 | 3255410.164485108 |
| -553.3440311806725 | 722.7300888735583 | 399879.1575061939 | 3258507.4901017286 |
| 2394.8844924415766 | -1340.9507666658833 | 403499.735748998 | 3258508.125037676 |
| 4161.623293281329 | 1181.438884424667 | 403499.47890492063 | 3255409.7267814083 |

La homografía es válida y QGIS puede importarla. La validación nueva impide confirmar esos controles al reabrir el editor. Esto no demuestra pérdida automática de datos: es una incompatibilidad al editar/guardar el caso existente.

Sugerencia: preservar explícitamente el modo antiguo o exigir una conversión elegida por el usuario; no reinterpretar silenciosamente cuatro controles válidos. Añadir un test con estos controles, además del caso existente de tres controles incompletos.

### 2. La malla de dos triángulos no reproduce rectángulos con perspectiva

El test test/raster/raster_georeference_session_test.dart, caso perspective quadrilateral stays free and yields an invertible homography, permite esta imagen de 1000 × 800:

| pixelX | pixelY | x | y |
| --- | --- | --- | --- |
| 120 | 70 | 500000 | 8660100 |
| 920 | 140 | 500200 | 8660100 |
| 780 | 740 | 500200 | 8660000 |
| 180 | 660 | 500000 | 8660000 |

Sin embargo, lib/src/raster/domain/projective_mesh.dart utiliza únicamente las cuatro esquinas completas de la imagen y dos triángulos en modo rectangle. lib/src/raster/presentation/raster_overlay_layer.dart dibuja esa malla con Canvas.drawVertices y coordenadas de textura afines por triángulo. Una homografía con perspectiva requiere más geometría o un muestreo proyectivo para conservar los controles interiores.

Reproducción numérica: interpretando el ejemplo en EPSG:32718, transformando los vértices a EPSG:3857 y realizando la interpolación de esos dos triángulos, los cuatro controles se desplazan respectivamente 4,903; 5,825; 3,301 y 10,836 m. La homografía completa reproduce 99 sondas con error máximo 3,73 × 10⁻⁹ m frente a una solución independiente. Son errores geométricos simulados, no mediciones de pantalla ni precisión de levantamiento.

Sugerencia: utilizar una malla suficiente para los rectángulos no afines, conservando la homografía, y probar que los puntos de control se dibujan en su posición. El test actual verifica la transformación pero no el renderizador.

## Interoperabilidad en Cloud Sync

Corregido localmente: el importador rechazaba rectangle cuando la homografía tenía perspectiva. Ahora utiliza la homografía completa en ambos modos, conservando SRC, originales, visibilidad y transparencia. Se añadió el ejemplo anterior como regresión PyQGIS y se verificó la creación de un ráster válido en EPSG:32718.

Pendiente identificado en el catálogo del plugin: Mapper ahora crea revisiones ZIP inmutables con el mismo nombre lógico, projectName y mapperGeneration. Su _latestRemote elige la mayor modifiedTime y desempata por id. Cloud Sync todavía lista los ZIP individuales: puede mostrar varias revisiones como filas separadas. Además, la caché de nombres vinculada al ID de archivo no se reutiliza entre revisiones antiguas que carezcan de projectName. Esto corresponde al plugin; no es un error de subida de Mapper. No se cambió esta selección en esta revisión.

## PDF y SRC

En la nueva exportación, DriveProjectBundle.snapshot copia recursivamente los archivos persistentes, obtiene un snapshot SQLite con VACUUM INTO y conserva el manifiesto, añadiendo inventario de tamaños/SHA256. La validación comprueba referencias relativePath, originalFile y renderedFile. No se encontró en esta ruta una exclusión de los PDF originales o las imágenes renderizadas de los ráster.

QGIS coloca la imagen renderizada del PDF mediante los controles y SRC guardados, y el PDF original queda como adjunto. Esto no implica que cualquier PDF tenga georreferenciación propia ni que se cargue directamente como GeoPDF. La exportación/subida de una versión nueva desde Android no se ejecutó en esta revisión; el código revisado y los respaldos locales no sustituyen esa comprobación de extremo a extremo.

## Evidencia local

Prueba del contrato de rectángulos: N:/DevDeliverables/Lithica-Cloud-Sync/push_20261109_224700/results/verify_20261109_174007_8167e2ffbe7b45b7ba3c9fb5c40ded9d/raster_import_audit.json.

Suite completa posterior: N:/DevDeliverables/Lithica-Cloud-Sync/push_20261109_224700/results/verify_20261109_174034_95d24da6d1ee47a1ab863b83a32f2b9f. Aprobadas 60 pruebas unitarias y ocho scripts PyQGIS, incluidos 56 escenarios de importación y nueve grupos ráster. Los respaldos reales mantuvieron sus originales intactos. Consultar los resultados individuales y los JSON de auditoría. No hubo nueva subida a Drive, publicación ni push.

Código del plugin instalado mediante UpdateOnly con respaldo en review_20261109_174142_648e3b9035894ee4b3b0284dca6e83bb. Las instancias de QGIS abiertas requieren recargar el plugin o reiniciar para usar el cambio.

Conservación previa al push autorizado: informes, resultados y scripts copiados a N:/DevDeliverables/Lithica-Cloud-Sync/push_20261109_224700 y verificados por archivo mediante SHA-256. Las cachés quedan excluidas. El manifiesto registra el commit base; el sello de publicación registra el commit finalmente enviado.
