# Copyright (c) 2026 Jordan Zavaleta
# This file is part of lithica-cloud-sync.
# lithica-cloud-sync is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

TEXT = {
    "en": {
        "stations": "Stations",
        "drawings": "Drawn geometries",
        "project": "Project",
        "manifest": "Backup information",
        "view_original": "View original",
        "disk_full": "Not enough disk space. Free space and try again.",
        "mismatch": "The backup does not match its name or folder in Drive. Sync it again from the app.",
        "cache_error": "The local cache folder cannot be used safely. Check the plugin profile folder.",
        "layer_error": "Could not open the project layers. Detail: {error}",
        "oauth_done": "Authorization completed. You may return to QGIS.",
        "oauth_failed": "Authorization failed. Return to QGIS and try again.",
        "cancel": "Cancel",
        "settings": "Settings",
        "auto": "Automatic (QGIS)",
        "language": "Language",
        "all": "All products",
        "recent": "Recent projects",
        "offline": "On this computer",
        "open_local": "Open local copy",
        "updated": "Update available",
        "latest": "Up to date",
        "remote": "In Drive",
        "update": "Download update and open",
        "no_match": "No matching projects",
        "empty_local": "No local projects yet",
        "zoom": "Zoom to the project when opening",
        "diagnostics": "Diagnostics",
        "log_empty": "No events in this session",
        "cancelled": "Operation cancelled",
        "cancelling": "Cancelling…",
        "validating": "Validating and extracting the backup…",
        "saving": "Preparing layers and rasters…",
        "refreshing": "Renewing Google access…",
        "project_in_use": "Remove this project's layers from the map before updating it.",
        "cache_busy": "Another operation is using the cache. Try again shortly.",
        "clear_confirm": "Remove {count} local copies ({size})? Their layers will be removed from the map and local edits will be lost. Files in Google Drive are not touched.",
        "clear_done": "Removed {count} local copies.",
        "nothing_clear": "There are no downloaded copies to remove.",
        "cache_size": "Local copies · {size}",
        "counts": "Layers and tables: {layers} · Photos: {photos} · Other attachments: {files}",
        "forbidden": "Access denied. Check the selected Google account and Drive permissions.",
        "missing_file": "The backup is unavailable. Refresh the list.",
        "network_error": "Check your internet connection or open a local copy.",
        "quota": "Drive request limit reached. Try again later.",
        "drive_error": "Google Drive could not complete the request. Try again.",
        "timeout": "Sign-in expired. Select Connect to try again.",
        "bad_archive": "The ZIP is invalid or incompatible with this plugin.",
        "permission_error": "File in use or permission denied. Check the local copy.",
        "local_missing": "Local copy missing. Refresh the list and download again.",
        "zoom_error": "Could not zoom to the project.",
        "download_error": "The downloaded ZIP does not match Drive. Refresh the list and retry.",
        "filter": "Filter by product",
        "source": "Project source",
        "title": "Lithica Cloud Sync",
        "connect": "Connect",
        "disconnect": "Disconnect",
        "refresh": "Refresh list",
        "search_placeholder": "Search loaded projects...",
        "download": "Download and open",
        "clear": "Clear cache",
        "connected": "Connected to Google Drive",
        "disconnected": "Select Connect to open Google in your browser.",
        "working": "Working...",
        "oauth_sign_in": "Sign in to Google in your default browser. Choose the account with your projects and allow read-only access to Drive.",
        "copy_link": "Copy link",
        "cancel_login": "Cancel",
        "link_copied": "Link copied. Paste it into another browser on this computer and sign in to Google.",
        "browser_failed": "Could not open your browser. Copy the link and paste it into a browser on this computer.",
        "oauth_missing": "Google sign-in is unavailable. Check the plugin's oauth_client.json file.",
        "no_projects": "No Lithica projects are accessible",
        "ready": "Ready",
        "projects_group": "Projects",
        "advanced_group": "Advanced",
        "about_button": "About / Credits",
        "about_title": "About Lithica Cloud Sync",
        "developed_by": "Developed by",
        "website": "Official Website (gisgeo.dev)",
        "download_play": "Download Lithica Explorer on Google Play",
        "linkedin": "LinkedIn Profile (Jordan Zavaleta)",
        "account_group": "Google Drive",
        "auth_expired": "Google authorization expired; reconnect",
        "task_list": "Loading projects from Google Drive…",
        "task_download": "Downloading and preparing the project…",
        "opening_project": "Opening layers in QGIS…",
        "project_opened": "Project opened: {name}",
        "transfer_error": "Could not complete the operation: {error}",
        "materials": "Project materials",
        "use_project_crs": "Use project CRS for the map",
        "crs_summary": "Lithica project CRS: {declared}\nQGIS map CRS: {view}\nLayer CRS: {layers}",
        "crs_unknown": "Not available",
        "pending_rasters": "{count} registered raster(s) are available as files; their app georeferencing has not been applied to the QGIS map.",
        "close": "Close",
        "photo_title": "Project photo",
        "click_photo": "Click to enlarge the photo",
        "photo_read_failed": "Could not read the image.",
        "zoom_in": "Zoom in (+)",
        "zoom_out": "Zoom out (−)",
        "fit_image": "Fit to window",
        "photo_zoom_hint": "Use the mouse wheel or buttons to zoom. Drag to move around the photo.",
        "view_materials": "View acquisition data and attachments",
        "download_for_materials": "Download a project to inspect its materials.",
        "materials_intro": "Select a station or file. Click a photo to enlarge it, or a video/audio to play it. Other files are listed separately. Read only.",
        "audiovisual": "Photos, videos and audio",
        "other_files": "Other files",
        "photo": "Photo",
        "photos": "Photos",
        "video": "Video",
        "videos": "Videos",
        "audio": "Audio",
        "audios": "Audio recordings",
        "other": "File",
        "play": "Play",
        "pause": "Pause",
        "stop": "Stop",
        "volume": "Volume",
        "play_video": "Play video",
        "play_audio": "Play audio",
        "click_to_play": "Click to open the player",
        "media_ready": "Ready to play",
        "media_unavailable": "This file cannot be played here. Try Open attachment in default application.",
        "materials_search": "Search stations, notes or files...",
        "select_material": "Select a station or attachment",
        "acquisition": "Acquisition data",
        "backup_files": "Backup files",
        "field": "Field",
        "value": "Value",
        "open_attachment": "Open attachment in default application",
        "no_preview": "No image preview. Select an image attachment to preview it.",
        "not_in_backup": "Unavailable in this backup",
        "preview_too_large": "Image exceeds the preview limit. Use Open attachment.",
        "materials_warning": "Some acquisition data could not be read:",
        "no_acquisition": "This project has no observation records. Included material is listed under Photos, videos and audio, or Other files.",
        "attachment_open_failed": "Could not open the attachment. Check the default application.",
    },
    "es": {
        "stations": "Estaciones",
        "drawings": "Geometrías dibujadas",
        "project": "Proyecto",
        "manifest": "Información del respaldo",
        "view_original": "Ver original",
        "disk_full": "No hay espacio suficiente en el disco. Libera espacio y reintenta.",
        "mismatch": "La copia no coincide con su nombre o carpeta en Drive. Sincronízala de nuevo desde la app.",
        "cache_error": "La carpeta de caché local no se puede usar con seguridad. Revisa el perfil del complemento.",
        "layer_error": "No se pudieron abrir las capas del proyecto. Detalle: {error}",
        "oauth_done": "Autorización completada. Ya puedes volver a QGIS.",
        "oauth_failed": "La autorización falló. Vuelve a QGIS e inténtalo de nuevo.",
        "cancel": "Cancelar",
        "settings": "Configuración",
        "auto": "Automático (QGIS)",
        "language": "Idioma",
        "all": "Todos los productos",
        "recent": "Proyectos recientes",
        "offline": "En esta computadora",
        "open_local": "Abrir copia local",
        "updated": "Actualización disponible",
        "latest": "Al día",
        "remote": "En Drive",
        "update": "Actualizar y abrir",
        "no_match": "Sin coincidencias",
        "empty_local": "Aún no hay copias locales",
        "zoom": "Acercar al proyecto al abrir",
        "diagnostics": "Diagnóstico",
        "log_empty": "Sin eventos en esta sesión",
        "cancelled": "Operación cancelada",
        "cancelling": "Cancelando…",
        "validating": "Validando y extrayendo la copia…",
        "saving": "Preparando capas y rásteres…",
        "refreshing": "Renovando el acceso a Google…",
        "project_in_use": "Retira del mapa las capas de este proyecto antes de actualizarlo.",
        "cache_busy": "Otra operación está usando la caché. Inténtalo de nuevo en un momento.",
        "clear_confirm": "¿Eliminar {count} copias locales ({size})? Sus capas se quitarán del mapa y se perderán las ediciones locales. Los archivos de Google Drive no se tocan.",
        "clear_done": "Se eliminaron {count} copias locales.",
        "nothing_clear": "No hay copias descargadas para eliminar.",
        "cache_size": "Copias locales · {size}",
        "counts": "Capas y tablas: {layers} · Fotos: {photos} · Otros adjuntos: {files}",
        "forbidden": "Acceso denegado. Revisa la cuenta de Google y los permisos de Drive.",
        "missing_file": "La copia ya no está disponible. Actualiza la lista.",
        "network_error": "Revisa tu conexión a Internet o abre una copia local.",
        "quota": "Se alcanzó el límite de solicitudes de Drive. Inténtalo más tarde.",
        "drive_error": "Google Drive no pudo completar la solicitud. Inténtalo de nuevo.",
        "timeout": "Venció el tiempo de inicio de sesión. Pulsa Conectar para reintentar.",
        "bad_archive": "El ZIP es inválido o incompatible con el complemento.",
        "permission_error": "Archivo en uso o acceso denegado. Revisa la copia local.",
        "local_missing": "Falta la copia local. Actualiza la lista y descarga de nuevo.",
        "zoom_error": "No se pudo ajustar la vista al proyecto.",
        "download_error": "El ZIP descargado no coincide con Drive. Actualiza la lista y reintenta.",
        "filter": "Filtrar por producto",
        "source": "Origen de proyectos",
        "title": "Lithica Cloud Sync",
        "connect": "Conectar",
        "disconnect": "Desconectar",
        "refresh": "Actualizar lista",
        "search_placeholder": "Buscar en proyectos cargados...",
        "download": "Descargar y abrir",
        "clear": "Limpiar caché",
        "connected": "Conectado a Google Drive",
        "disconnected": "Pulsa Conectar para abrir Google en tu navegador.",
        "working": "Procesando...",
        "oauth_sign_in": "Inicia sesión en Google en tu navegador predeterminado. Elige la cuenta con tus proyectos y permite el acceso de solo lectura a Drive.",
        "copy_link": "Copiar enlace",
        "cancel_login": "Cancelar",
        "link_copied": "Enlace copiado. Pégalo en otro navegador de esta computadora e inicia sesión en Google.",
        "browser_failed": "No se pudo abrir el navegador. Copia el enlace y pégalo en un navegador de esta computadora.",
        "oauth_missing": "No se pudo iniciar sesión en Google. Revisa el archivo oauth_client.json del complemento.",
        "no_projects": "No hay proyectos Lithica accesibles",
        "ready": "Listo",
        "projects_group": "Proyectos",
        "advanced_group": "Avanzado",
        "about_button": "Acerca de / Créditos",
        "about_title": "Acerca de Lithica Cloud Sync",
        "developed_by": "Desarrollado por",
        "website": "Página Web oficial (gisgeo.dev)",
        "download_play": "Descarga Lithica Explorer en Google Play",
        "linkedin": "Perfil en LinkedIn (Jordan Zavaleta)",
        "account_group": "Google Drive",
        "auth_expired": "Autorización de Google expirada; vuelve a conectar",
        "task_list": "Consultando proyectos en Google Drive…",
        "task_download": "Descargando y preparando el proyecto…",
        "opening_project": "Abriendo capas en QGIS…",
        "project_opened": "Proyecto abierto: {name}",
        "transfer_error": "No se pudo completar la operación: {error}",
        "materials": "Material del proyecto",
        "use_project_crs": "Usar SRC del proyecto en el mapa",
        "crs_summary": "SRC del proyecto Lithica: {declared}\nSRC del mapa QGIS: {view}\nSRC de las capas: {layers}",
        "crs_unknown": "No disponible",
        "pending_rasters": "Hay {count} ráster(s) disponibles como archivos; su georreferenciación de la app todavía no se aplica al mapa QGIS.",
        "close": "Cerrar",
        "photo_title": "Foto del proyecto",
        "click_photo": "Haz clic para ampliar la foto",
        "photo_read_failed": "No se pudo leer la imagen.",
        "zoom_in": "Acercar (+)",
        "zoom_out": "Alejar (−)",
        "fit_image": "Ajustar a la ventana",
        "photo_zoom_hint": "Usa la rueda del ratón o los botones para ampliar. Arrastra para recorrer la foto.",
        "view_materials": "Ver datos de adquisición y adjuntos",
        "download_for_materials": "Descarga un proyecto para consultar su material.",
        "materials_intro": "Selecciona una estación o un archivo. Haz clic en una foto para ampliarla o en un video/audio para reproducirlo. Los demás archivos se muestran aparte. Solo lectura.",
        "audiovisual": "Fotos, videos y audios",
        "other_files": "Otros archivos",
        "photo": "Foto",
        "photos": "Fotos",
        "video": "Video",
        "videos": "Videos",
        "audio": "Audio",
        "audios": "Audios",
        "other": "Archivo",
        "play": "Reproducir",
        "pause": "Pausar",
        "stop": "Detener",
        "volume": "Volumen",
        "play_video": "Reproducir video",
        "play_audio": "Reproducir audio",
        "click_to_play": "Haz clic para abrir el reproductor",
        "media_ready": "Listo para reproducir",
        "media_unavailable": "No se puede reproducir este archivo aquí. Prueba Abrir adjunto en aplicación predeterminada.",
        "materials_search": "Buscar estaciones, notas o archivos...",
        "select_material": "Selecciona una estación o un adjunto",
        "acquisition": "Datos de adquisición",
        "backup_files": "Archivos del respaldo",
        "field": "Campo",
        "value": "Valor",
        "open_attachment": "Abrir adjunto en aplicación predeterminada",
        "no_preview": "Sin vista previa. Selecciona una imagen adjunta para visualizarla.",
        "not_in_backup": "No disponible en este respaldo",
        "preview_too_large": "La imagen supera el límite de vista previa. Usa Abrir adjunto.",
        "materials_warning": "No se pudieron leer algunos datos de adquisición:",
        "no_acquisition": "Este proyecto no tiene registros de observaciones. El material incluido aparece en Fotos, videos y audios, o en Otros archivos.",
        "attachment_open_failed": "No se pudo abrir el adjunto. Revisa la aplicación predeterminada.",
    },
}


LANGUAGE_KEY = "LithicaDriveSync/languageMode"


def language_mode(settings):
    mode = settings.value(LANGUAGE_KEY, "auto")
    return mode if mode in ("auto", "en", "es") else "auto"


def current_translator():
    from qgis.core import QgsApplication, QgsSettings

    mode = language_mode(QgsSettings())
    return Translator(QgsApplication.locale() if mode == "auto" else mode)


class Translator:
    def __init__(self, locale: str):
        language = str(locale).strip().lower().replace("-", "_").split("_")[0]
        self.locale = "es" if language == "es" else "en"

    def text(self, key: str) -> str:
        return TEXT[self.locale].get(key, TEXT["en"].get(key, key))

    def error(self, error):
        from errno import ENOSPC
        from urllib.error import HTTPError, URLError

        from .archive import ArchiveError
        from .cache import CacheError
        from .models import LayerError
        from .sync_service import SyncError
        from .config import ConfigError
        from .drive_client import DriveError
        from .oauth import OAuthError

        cause = error.__cause__
        if isinstance(cause, OSError) and cause.errno == ENOSPC:
            return self.text("disk_full")
        if isinstance(error, ConfigError):
            key = "oauth_missing"
        elif isinstance(cause, HTTPError):
            key = {401: "auth_expired", 403: "forbidden", 404: "missing_file",
                   429: "quota"}.get(cause.code, "drive_error")
        elif isinstance(cause, (URLError, TimeoutError)):
            key = "network_error"
        elif isinstance(error, OAuthError):
            key = {"access_denied": "forbidden", "Authorization timed out": "timeout",
                   "Authorization cancelled": "cancelled"}.get(str(error), "auth_expired")
        elif isinstance(error, DriveError):
            key = "drive_error"
        elif isinstance(error, ArchiveError):
            key = "bad_archive"
        elif isinstance(error, PermissionError):
            key = "permission_error"
        elif isinstance(error, OSError) and error.errno == ENOSPC:
            key = "disk_full"
        elif isinstance(error, SyncError) and str(error) not in TEXT["en"]:
            key = "mismatch"
        elif isinstance(error, CacheError):
            key = "cache_error"
        elif isinstance(error, LayerError):
            return self.text("layer_error").format(error=error)
        elif str(error) in TEXT["en"]:
            key = str(error)
        else:
            return self.text("transfer_error").format(error=str(error) or type(error).__name__)
        return self.text(key)
