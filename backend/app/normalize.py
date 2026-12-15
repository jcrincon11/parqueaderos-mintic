"""Limpieza de texto, placas y normalización de Macro-Áreas."""
import re
import unicodedata

MACRO_AREAS: list[tuple[str, str]] = [
    # (slug, nombre)
    ("despacho-ministro", "Despacho Ministro"),
    ("secretaria-general", "Secretaría General"),
    ("viceministerio-ctv", "Viceministerio de Conectividad"),
    ("viceministerio-td", "Viceministerio de Transformación Digital"),
    ("subdireccion-administrativa", "Subdirección Administrativa"),
    ("oficinas-asesoras", "Oficinas Asesoras / Control"),
    ("servicios-generales", "Servicios Generales / Esquema"),
    ("especiales", "Especiales / Visitantes"),
]

# Macro-área por defecto: patinetas (sin columna de área) y cupos sin área reconocible
DEFAULT_AREA_SLUG = "subdireccion-administrativa"


def clean_text(value) -> str | None:
    """Quita \\xa0, espacios repetidos y espacios al inicio/fin de cada línea."""
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = str(int(value)) if float(value).is_integer() else str(value)
    s = str(value).replace("\xa0", " ").replace("\r", "")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.split("\n")]
    s = "\n".join(ln for ln in lines if ln)
    return s or None


def fold(s: str | None) -> str:
    """MAYÚSCULAS sin tildes ni signos, para comparar textos de área."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKD", s.upper())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^A-Z0-9]+", " ", s).strip()


# --- Placas -----------------------------------------------------------------
# Carros: ABC123. Motos: ABC12D / ABC12 (antiguas). También 6CH24H (escoltas).
_PLATE_TOKEN = re.compile(r"\b([A-Z0-9]{2,3})[\s\-]*([0-9]{2,3}[A-Z]?)\b")


def extract_plates(text: str | None) -> list[str]:
    """Devuelve las placas normalizadas (sin espacios/guiones) contenidas en una celda.

    'BWC261, BTW667\\nUUO928' -> ['BWC261', 'BTW667', 'UUO928']
    'NJS782\\n(Eléctrico)'     -> ['NJS782']
    'QPZ 070' / 'LMZ-826'      -> ['QPZ070'] / ['LMZ826']
    """
    if not text:
        return []
    t = re.sub(r"\([^)]*\)", " ", text.upper())   # quita notas entre paréntesis
    plates = []
    for a, b in _PLATE_TOKEN.findall(t):
        p = a + b
        if re.search(r"[A-Z]", p) and len(p) >= 5 and p not in plates:
            plates.append(p)
    return plates


def normalize_plate_input(text: str | None) -> str | None:
    """Normaliza lo que digita un usuario en el portal.

    Mayúsculas, sin guiones/espacios internos por placa, varias placas separadas
    por ', ' y se conservan notas entre paréntesis.
    """
    text = clean_text(text)
    if not text:
        return None
    notes = re.findall(r"\([^)]*\)", text)
    plates = extract_plates(text)
    if not plates:
        return re.sub(r"[\s\-]+", "", text.upper())
    out = ", ".join(plates)
    if notes:
        out += " " + " ".join(notes)
    return out


# --- Macro-Áreas ------------------------------------------------------------
# Reglas ordenadas: (regex sobre texto "fold", slug). La primera que coincide gana.
_AREA_RULES: list[tuple[str, str]] = [
    (r"\bDISCAPACITAD|\bVISITANTE|VEHICULO ELECTRICO|AGENCIA NACIONAL DIGITAL", "especiales"),
    (r"VICEM\w* (DE )?CONECTIVIDAD|\bCTV\b|INDUSTRIA DE COMUNICACIONES"
     r"|INSPECCION|SUBDIRECCION DE OPERACIONES|RADIO ?DIFU", "viceministerio-ctv"),
    (r"VICEM\w* (DE )?TRAN\w*FORMACION DIGITAL|VICEMINISTERIO TD|\bVTD\b|GOBIERNO DIGITAL"
     r"|APROPIACION|HABILIDADES DIGITALES", "viceministerio-td"),
    (r"SUBDIRECCION ADMIN", "subdireccion-administrativa"),
    (r"^DESPACHO( MINISTR[OA])?$|\bDM\b", "despacho-ministro"),
    (r"SECRETARIA GENERAL|\bSG\b|TESORERIA|PRESUPUESTO|FINANCIERA|CARTERA|GESTION DOCUMENTAL"
     r"|GESTION PENSIONAL",
     "secretaria-general"),
    (r"^OF\b|OFICINA", "oficinas-asesoras"),
    (r"SERV\w* GENERALES|ESQUEMA|VIGILANCIA", "servicios-generales"),
]


def is_moto_sorteo(area_label: str | None) -> bool:
    """MOTOS: la columna de área marca el sorteo con 'SORTEO' o 'RIFA' (p. ej. 'RIFA CTV')."""
    words = fold(area_label).split()
    return "SORTEO" in words or "RIFA" in words


def map_macro_area(*candidates: str | None) -> str | None:
    """Prueba cada texto candidato (en orden) contra las reglas. None = sin asignar."""
    for c in candidates:
        f = fold(c)
        if not f:
            continue
        for pattern, slug in _AREA_RULES:
            if re.search(pattern, f):
                return slug
    return None


def slugify(s: str) -> str:
    return re.sub(r"\s+", "-", fold(s).lower())
