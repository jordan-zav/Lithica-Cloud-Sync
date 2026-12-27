# Cambios

## 2.1.1 (27 de diciembre de 2026)

- Se renombra la constante de la dirección de intercambio OAuth, que el análisis de seguridad del repositorio de QGIS marcaba como contraseña. No cambia el funcionamiento.

## 2.1.0 (27 de diciembre de 2026)

### Idiomas
- El panel sigue el idioma de QGIS: español para cualquier variante regional e inglés para el resto.
- Selector manual: automático, español o inglés.
- Errores de Google Drive, de la copia descargada y de la página de autorización en el idioma elegido.

### Panel
- Sección de Google Drive con cuenta, estado y desconexión.
- Lista de proyectos con buscador, filtros Explorer y Mapper, nombre, fecha, tamaño y estado de cada copia.
- Barra de progreso con porcentaje y tamaño, y botón Cancelar durante la descarga.
- Resumen del proyecto abierto: nombre, SRC, capas, fotografías y otros adjuntos.
- Visor de material por estación: fotos, videos y audios junto a los datos tomados en el punto; las geometrías dibujadas y los demás archivos van aparte.
- Configuración siempre visible: idioma, zoom automático, limpieza de caché y diagnóstico.
- Colores de la marca y paleta de QGIS en el resto, para temas claros y oscuros.

### Funciones
- Referencia corta en lugar del identificador largo hasta conocer el nombre del proyecto.
- Copias locales que se abren sin conexión y lista de proyectos recientes.
- Detección de versiones nuevas en Drive; los archivos idénticos no se descargan otra vez.
- Limpiar caché pide confirmación, quita del mapa las capas abiertas y borra todas las copias descargadas.
- Zoom automático al proyecto, desactivable.
- En Windows la sesión de Google se conserva entre aperturas de QGIS sin contraseña maestra, cifrada para el usuario del equipo.

### Correcciones
- Los puntos de observación con el estilo por defecto de Explorer se muestran con un marcador visible; los estilos personalizados se respetan y el GeoPackage no cambia.
- El panel ya no se corta al estrecharlo ni muestra filas alternas de color.
- Descargar, renovar el acceso y consultar Drive se ejecutan fuera de la interfaz.
- Desactivar o recargar el complemento cancela la descarga pendiente y libera la caché.
- Una descarga fallida o cancelada conserva la copia anterior.

## 2.0.4

- Publicada bajo GPL-3.0-or-later.
- Proyectos de Lithica Explorer y Lithica Mapper, visor del material del respaldo, rásteres de Mapper y compatibilidad con QGIS 3.34 y 4.
