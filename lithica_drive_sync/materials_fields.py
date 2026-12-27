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

"""Arrange one acquisition record as titled groups of readable values."""

import re

LABELS = {
    "latitude": ("Latitude (WGS 84)", "Latitud (WGS 84)"),
    "longitude": ("Longitude (WGS 84)", "Longitud (WGS 84)"),
    "elevationMeters": ("Elevation (m)", "Altitud (m)"),
    "recordedAt": ("Recorded", "Registrado"),
    "gpsQuality": ("GPS quality", "Calidad GPS"),
    "sampleId": ("Sample / station", "Muestra / estación"),
    "sampleType": ("Sample type", "Tipo de muestra"),
    "lithology": ("Lithology", "Litología"),
    "alteration": ("Alteration", "Alteración"),
    "mineralization": ("Mineralization", "Mineralización"),
    "weathering": ("Weathering", "Meteorización"),
    "ucs_mpa": ("UCS (MPa)", "UCS (MPa)"),
    "rqd_percent": ("RQD (%)", "RQD (%)"),
    "discontinuity_spacing": ("Discontinuity spacing", "Espaciamiento"),
    "discontinuity_persistence": ("Persistence", "Persistencia"),
    "discontinuity_aperture": ("Aperture", "Abertura"),
    "discontinuity_roughness": ("Roughness", "Rugosidad"),
    "discontinuity_infill": ("Infill", "Relleno"),
    "discontinuity_weathering": ("Joint weathering", "Meteorización de juntas"),
    "groundwater_condition": ("Groundwater", "Agua subterránea"),
    "joint_sets_number_jn": ("Joint sets (Jn)", "Familias (Jn)"),
    "stress_reduction_factor_srf": ("Stress reduction (SRF)", "Factor de esfuerzo (SRF)"),
    "version": ("Version", "Versión"),
    "orientation_applied": ("Orientation applied", "Orientación aplicada"),
    "ucs_rating": ("UCS rating", "Puntaje UCS"),
    "rqd_rating": ("RQD rating", "Puntaje RQD"),
    "spacing_rating": ("Spacing rating", "Puntaje de espaciamiento"),
    "discontinuity_condition_rating": ("Condition rating", "Puntaje de condición"),
    "groundwater_rating": ("Groundwater rating", "Puntaje de agua"),
    "orientation_adjustment": ("Orientation adjustment", "Ajuste por orientación"),
    "total": ("RMR total", "RMR total"),
    "rock_mass_class": ("Rock mass class", "Clase de macizo"),
    "description": ("Description", "Descripción"),
    "q_value": ("Q value", "Valor Q"),
    "rqd": ("RQD", "RQD"),
    "jn": ("Jn", "Jn"),
    "jr": ("Jr", "Jr"),
    "ja": ("Ja", "Ja"),
    "jw": ("Jw", "Jw"),
    "srf": ("SRF", "SRF"),
    "strike": ("Strike", "Rumbo"),
    "dip": ("Dip", "Buzamiento"),
    "dipDirection": ("Dip direction", "Dirección de buzamiento"),
}

GEOMETRY = {
    "dataPoint": ("Observation point", "Punto de observación"),
    "point": ("Point", "Punto"),
    "line": ("Line", "Línea"),
    "polygon": ("Polygon", "Polígono"),
}

# Order followed by the observation sheet in Lithica Explorer.
NESTED = (
    ("structuralOrientation", ("Structural orientation", "Orientación estructural")),
    ("classificationResult", ("Classification", "Clasificación")),
    ("qapfResult", ("QAPF diagram", "Diagrama QAPF")),
    ("tasResult", ("TAS diagram", "Diagrama TAS")),
)


def pick(pair, locale):
    return pair[locale == "es"]


def label(key, locale):
    key = str(key)
    if key in LABELS:
        return pick(LABELS[key], locale)
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", key).replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def readable(value, locale):
    if isinstance(value, bool):
        return pick(("Yes", "Sí") if value else ("No", "No"), locale)
    if isinstance(value, float):
        return f"{value:.7f}".rstrip("0").rstrip(".") if abs(value) < 1000 else f"{value:.2f}"
    return str(value).strip()


def short_date(value):
    text = str(value or "")
    return text[:16].replace("T", " ")


def rows(value, locale, prefix="", depth=0):
    """Flatten nested records and drop everything that was left empty."""
    if depth > 6 or value is None or value == "" or value == [] or value == {}:
        return []
    if isinstance(value, dict):
        entries = [(label(key, locale), item) for key, item in value.items()]
    elif isinstance(value, list):
        entries = [(str(index), item) for index, item in enumerate(value, 1)]
    else:
        return [(prefix, readable(value, locale))]
    result = []
    for name, item in entries:
        result += rows(item, locale, f"{prefix} · {name}" if prefix else name, depth + 1)
    return result


def fields(record, keys, locale):
    return [(label(key, locale), short_date(record[key]) if key == "recordedAt" else readable(record[key], locale))
            for key in keys if record.get(key) not in (None, "", [], {})]


def sections(observation, locale):
    location = observation.get("location")
    location = location if isinstance(location, dict) else {}
    form = observation.get("templateFields")
    groups = [
        (("Point data", "Datos del punto"),
         fields(location, ("latitude", "longitude", "elevationMeters"), locale)
         + fields(observation, ("recordedAt", "gpsQuality", "sampleType"), locale)),
        (("Field geology", "Geología de campo"),
         fields(observation, ("lithology", "alteration", "mineralization", "weathering"), locale)),
        (("Field form", "Ficha de campo"), rows(form, locale)),
    ]
    groups += [(title, rows(observation.get(key), locale)) for key, title in NESTED]
    groups += [
        (("Discontinuities", "Discontinuidades"), rows(observation.get("discontinuities"), locale)),
        (("RMR rating", "Valoración RMR"), rows(observation.get("rmrRating"), locale)),
        (("Barton Q", "Q de Barton"), rows(observation.get("bartonQRating"), locale)),
        (("Notes", "Notas"), [("", readable(observation["notes"], locale))] if observation.get("notes") else []),
        (("Tags", "Etiquetas"), [("", ", ".join(map(str, observation["tags"])))]
         if isinstance(observation.get("tags"), list) and observation["tags"] else []),
    ]
    return [(pick(title, locale), values) for title, values in groups if values]


def heading(observation, locale):
    """Title and subtitle shown for a station; internal identifiers stay hidden."""
    kind = observation.get("geometryType")
    kind = pick(GEOMETRY.get(kind, ("Observation", "Observación")), locale)
    title = str(observation.get("title") or "").strip()
    sample = str(observation.get("sampleId") or "").strip()
    date = short_date(observation.get("recordedAt"))
    name = title or sample or kind
    details = [kind] if name != kind else []
    if sample and sample != name:
        details.insert(0, sample)
    if date:
        details.append(date)
    return name, " · ".join(details)
