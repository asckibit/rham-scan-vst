from datetime import datetime, timezone
from difflib import get_close_matches
import hashlib
import io
import json
import os
import platform
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import ProxyHandler, Request, build_opener

try:
    from PIL import Image, ImageTk

    PIL_DISPONIBLE = True
except Exception:
    Image = None
    ImageTk = None
    PIL_DISPONIBLE = False


APP_TITULO = "RHAM SCAN VST v1.5"
COLOR_FONDO = "#0E1116"
COLOR_PANEL = "#15181E"
COLOR_BORDE = "#262B36"
COLOR_TEXTO = "#E6EDF3"
COLOR_MUTED = "#9AA4B2"
COLOR_ACENTO = "#F97316"
COLOR_DESCRIPCION = "#d5f711"
COLOR_DAW = "#7DD3FC"
COLOR_EXITO = "#22C55E"
COLOR_ERROR = "#EF4444"
COLOR_INFO_IA = "#38BDF8"  # mismo azul que "Formato: VST3 · Arq: 64-bit"

PROVEEDORES_IA = ["Groq", "Gemini"]
MODELO_GEMINI_DEFECTO = "gemini-3.5-flash-lite"
MODELO_GROQ_DEFECTO = "openai/gpt-oss-120b"
TAMANO_LOTE_IA = 30
MAX_INTENTOS_IA = 2
FALLBACK_HONESTO = "Módulo o efecto de audio (sin detalle confirmado)"

URL_LISTADO_IMAGENES = "https://raw.githubusercontent.com/asckibit/rham-scan-vst-data/main/imagenes_vst.json"
COLOR_FONDO_MINIATURA = (16, 19, 24)  # #101318

RUTAS_VST_DEFECTO = [
    r"C:\Program Files\Common Files\VST3",
    r"C:\Program Files\VstPlugins",
    r"C:\Program Files\Steinberg\VstPlugins",
]

URLS_OPENAI_COMPATIBLE = {
    "groq": "https://api.groq.com/openai/v1/chat/completions",
}

CARPETAS_TECNICAS_IGNORAR = {
    "vst3",
    "vstplugins",
    "plugins",
    "common files",
    "steinberg",
    "contents",
    "x64",
    "x86",
    "x86_64",
    "x86_64-win",
    "win64",
    "win32",
    "arm64",
}

# Carpetas que son el propio plugin (bundles), no un fabricante
EXTENSIONES_BUNDLE = (".vst3", ".vst", ".dll")

TEXTOS_LOCALES_CONOCIDOS = {
    "Ecualizador de audio para modelar frecuencias y balance tonal.",
    "Procesador dinámico (compresor, limitador o puerta) para control de transientes y nivel.",
    "Efecto espacial (reverb o delay) para profundidad y ambientación.",
    "Efecto de modulación para movimiento, amplitud o carácter estéreo.",
    "Procesador de saturación o distorsión para armónicos y calidez.",
    "Sintetizador o instrumento virtual para generación de sonidos y melodías.",
    "Utilidad de mezcla, medición o control de señal.",
    "Módulo o efecto de audio de sesión.",
    FALLBACK_HONESTO,
}


def limpiar_variables_proxy():
    for clave in (
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "FTP_PROXY",
        "http_proxy",
        "https_proxy",
        "all_proxy",
        "ftp_proxy",
    ):
        os.environ.pop(clave, None)


def _sanitizar_url(url: str) -> str:
    limpia = (url or "").strip()
    m = re.match(r"^\[[^\]]+\]\((https?://[^)\s]+)\)$", limpia)
    if m:
        limpia = m.group(1)
    limpia = limpia.strip("[]()\"' ")
    return limpia


def modelo_defecto_por_proveedor(proveedor: str) -> str:
    prov = (proveedor or "").strip().lower()
    if prov == "groq":
        return MODELO_GROQ_DEFECTO
    return MODELO_GEMINI_DEFECTO


def obtener_directorio_portable() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def detectar_fabricante_limpio(ruta_archivo: str, base_escaneo: str) -> str:
    carpeta_actual = os.path.dirname(os.path.abspath(ruta_archivo))
    base_abs = os.path.abspath(base_escaneo) if base_escaneo else ""

    while carpeta_actual:
        if base_abs and os.path.normcase(carpeta_actual) == os.path.normcase(base_abs):
            break
        nombre_dir = os.path.basename(carpeta_actual).strip()
        if not nombre_dir or re.match(r"^[A-Za-z]:\\?$", carpeta_actual):
            break
        nombre_bajo = nombre_dir.lower()
        if nombre_bajo not in CARPETAS_TECNICAS_IGNORAR and not nombre_bajo.endswith(EXTENSIONES_BUNDLE):
            return nombre_dir
        padre = os.path.dirname(carpeta_actual)
        if padre == carpeta_actual:
            break
        carpeta_actual = padre

    return "Desconocido"


def categorizar_plugin_auto(nombre: str, fabricante: str, ruta: str = "") -> str:
    texto = f"{nombre} {fabricante} {ruta}".lower()

    reglas = [
        (
            "EQ",
            [
                r"\beq\b",
                r"\bequal",
                r"\bfilter\b",
                r"\bfiltros?\b",
                r"\bnotch\b",
                r"\bpeq\b",
                r"\bpro-q\b",
                r"\b1a equalizer\b",
            ],
        ),
        (
            "DYN",
            [
                r"\bcomp\b",
                r"\bcompress",
                r"\blimit",
                r"\bgate\b",
                r"\bexpand",
                r"\btransient\b",
                r"\bbittersweet\b",
                r"\bbrickwall\b",
                r"\bde-?ess",
                r"\bduck\b",
            ],
        ),
        (
            "SPACE",
            [
                r"\breverb\b",
                r"\bdelay\b",
                r"\becho\b",
                r"\bvalhalla\b",
                r"\bplate\b",
                r"\bhall\b",
                r"\broom\b",
                r"\bping\s*pong\b",
            ],
        ),
        (
            "MOD",
            [
                r"\bchorus\b",
                r"\bflanger\b",
                r"\bphaser\b",
                r"\bvibrato\b",
                r"\btremolo\b",
                r"\brotary\b",
                r"\bautopan\b",
                r"\bauto-?pan\b",
                r"\bmod\b",
            ],
        ),
        (
            "SAT",
            [
                r"\bsaturat",
                r"\bdistort",
                r"\boverdrive\b",
                r"\bfuzz\b",
                r"\bdrive\b",
                r"\bcrunch\b",
                r"\btape\b",
                r"\bclip\b",
                r"\bwave ?shaper\b",
                r"\bbytewrecker\b",
            ],
        ),
        (
            "SYNTH",
            [
                r"\bsynth\b",
                r"\bbass\b",
                r"\bsub\b",
                r"\b303\b",
                r"\babsynth\b",
                r"\bserum\b",
                r"\bdiva\b",
                r"\bpiano\b",
                r"\bkeys\b",
                r"\borgan\b",
                r"\bpad\b",
                r"\blead\b",
                r"\barp\b",
                r"\bdrum\b",
                r"\bbattery\b",
                r"\bezbass\b",
                r"\bmontage\b",
                r"\bvst ?instrument\b",
            ],
        ),
        (
            "UTIL",
            [
                r"\bmeter\b",
                r"\banalyzer\b",
                r"\btuner\b",
                r"\bgain\b",
                r"\butility\b",
                r"\bmono\b",
                r"\bstereo\b",
                r"\bscope\b",
                r"\bwaveshell\b",
            ],
        ),
    ]

    for categoria, patrones in reglas:
        for pat in patrones:
            if re.search(pat, texto):
                return categoria
    return "OTRO"


def regla_local_descripcion(plugin: dict) -> str:
    cat = str(plugin.get("categoria") or "").strip().upper()
    fmt = str(plugin.get("formato") or "").strip()
    mapa_cat = {
        "EQ": "Ecualizador de audio para modelar frecuencias y balance tonal.",
        "DYN": "Procesador dinámico (compresor, limitador o puerta) para control de transientes y nivel.",
        "SPACE": "Efecto espacial (reverb o delay) para profundidad y ambientación.",
        "MOD": "Efecto de modulación para movimiento, amplitud o carácter estéreo.",
        "SAT": "Procesador de saturación o distorsión para armónicos y calidez.",
        "SYNTH": "Sintetizador o instrumento virtual para generación de sonidos y melodías.",
        "UTIL": "Utilidad de mezcla, medición o control de señal.",
        "OTRO": "Módulo o efecto de audio de sesión.",
    }
    if cat in mapa_cat:
        return mapa_cat[cat]
    if fmt:
        return f"Plugin {fmt} para procesamiento o generación de audio en sesión."
    return FALLBACK_HONESTO


def _extraer_json_objeto(texto: str) -> dict:
    limpio = (texto or "").strip()
    if not limpio:
        return {}
    if limpio.startswith("```"):
        limpio = re.sub(r"^```(?:json)?\s*", "", limpio, flags=re.IGNORECASE)
        limpio = re.sub(r"\s*```$", "", limpio)
    inicio = limpio.find("{")
    fin = limpio.rfind("}")
    if inicio != -1 and fin != -1 and fin > inicio:
        fragmento = limpio[inicio : fin + 1]
        try:
            parsed = json.loads(fragmento)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            pass
    try:
        parsed = json.loads(limpio)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _llamar_ia_texto(
    prompt: str,
    proveedor: str,
    api_key: str,
    modelo: str,
    timeout: int = 90,
) -> str:
    limpiar_variables_proxy()
    prov = (proveedor or "Groq").strip().lower()
    api_key = re.sub(r"\s+", "", (api_key or "").strip())
    modelo_limpio = re.sub(
        r"\s+",
        "",
        (modelo or modelo_defecto_por_proveedor(prov)).removeprefix("models/").strip().strip("[]"),
    )

    if not api_key:
        raise ValueError("Falta la API Key.")
    if not modelo_limpio:
        raise ValueError("Falta el nombre del modelo.")

    opener = build_opener(ProxyHandler({}))

    if prov in URLS_OPENAI_COMPATIBLE:
        url = _sanitizar_url(URLS_OPENAI_COMPATIBLE[prov])
        payload = {
            "model": modelo_limpio,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
        }
        req = Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
                "User-Agent": f"{APP_TITULO}/1.5",
            },
            method="POST",
        )
        with opener.open(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        choices = data.get("choices") or []
        if not choices:
            return ""
        msg = (choices[0] or {}).get("message") or {}
        return str(msg.get("content") or "")

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{quote(modelo_limpio, safe='')}:generateContent"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2},
    }
    req = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
            "User-Agent": f"{APP_TITULO}/1.5",
        },
        method="POST",
    )
    with opener.open(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    partes = (
        ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts")
        or []
    )
    texto = "".join(
        str(pt.get("text", ""))
        for pt in partes
        if isinstance(pt, dict)
    )
    if not texto.strip():
        motivo = (data.get("promptFeedback") or {}).get("blockReason")
        if motivo:
            raise RuntimeError(f"Gemini no generó texto. Motivo de bloqueo: {motivo}")
    return texto


def probar_conexion_ia(proveedor: str, api_key: str, modelo: str) -> tuple[bool, str]:
    try:
        respuesta = _llamar_ia_texto(
            "Responde únicamente con la palabra OK.",
            proveedor=proveedor,
            api_key=api_key,
            modelo=modelo,
            timeout=90,
        )
        if respuesta.strip():
            return True, f"OK · Conexión verificada con {proveedor}."
        return False, "FALLA · Respuesta vacía de la API."
    except HTTPError as e:
        detalle = ""
        try:
            cuerpo = e.read().decode("utf-8", errors="ignore").strip()
            if cuerpo:
                detalle = f" -> {cuerpo[:500]}"
        except Exception:
            pass
        return False, f"FALLA · HTTP {e.code}: {e.reason}{detalle}"
    except URLError as e:
        return False, f"FALLA · Red: {e.reason}"
    except Exception as e:
        return False, f"FALLA · {type(e).__name__}: {e}"


def describir_lote_ia(
    lote_plugins: list[dict],
    proveedor: str,
    api_key: str,
    modelo: str,
) -> dict[str, str]:
    api_key = re.sub(r"\s+", "", (api_key or "").strip())
    modelo = (modelo or modelo_defecto_por_proveedor(proveedor)).strip()
    if not api_key or not lote_plugins:
        return {}

    items = [
        {
            "id": str(idx),
            "nombre": str(p.get("nombre") or ""),
            "fabricante": str(p.get("fabricante") or ""),
            "categoria": str(p.get("categoria") or ""),
            "formato": str(p.get("formato") or ""),
        }
        for idx, p in enumerate(lote_plugins)
    ]

    prompt = (
        "Eres un asistente técnico de producción musical. Responde ÚNICAMENTE con un objeto JSON válido "
        "donde cada clave sea el 'id' (como texto) y el valor sea una descripción breve en español "
        "(máximo 18 palabras, sin saltos de línea) de qué hace ese plugin VST. "
        f"Si no tienes certeza de qué hace un plugin, usa exactamente: '{FALLBACK_HONESTO}'. "
        "No inventes funciones ni agregues texto fuera del JSON.\n"
        f"Plugins: {json.dumps(items, ensure_ascii=False)}"
    )

    texto_resp = _llamar_ia_texto(
        prompt,
        proveedor=proveedor,
        api_key=api_key,
        modelo=modelo,
        timeout=90,
    )
    mapa_id = _extraer_json_objeto(texto_resp)

    resultado: dict[str, str] = {}
    for idx, p in enumerate(lote_plugins):
        clave_ruta = str(p.get("ruta") or p.get("nombre") or "")
        valor = str(mapa_id.get(str(idx), "")).strip()
        valor = re.sub(r"\s+", " ", valor)
        if valor:
            resultado[clave_ruta] = valor
    return resultado


def _http_get_json(url: str, timeout: int = 8) -> dict:
    limpiar_variables_proxy()
    url_limpia = _sanitizar_url(url)
    opener = build_opener(ProxyHandler({}))
    req = Request(
        url_limpia,
        headers={
            "User-Agent": f"{APP_TITULO}/1.5 (https://github.com/rham-scan-vst; open-catalog-lookup)",
            "Accept": "application/json",
        },
    )
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


# ---------------------------------------------------------------------------
# Imágenes oficiales desde el listado de GitHub
# ---------------------------------------------------------------------------

def _norm_clave(texto: str) -> str:
    """Normaliza un nombre para comparar: minúsculas, sin extensión, sin paréntesis, sin signos."""
    t = (texto or "").lower().strip()
    t = re.sub(r"\.(vst3?|dll)$", "", t)
    t = re.sub(r"\(.*?\)", "", t)
    return re.sub(r"[^a-z0-9]", "", t)


def sincronizar_listado_github(ruta_local: str):
    """
    Descarga el listado desde GitHub si cambió su versión.
    Devuelve (listado_dict_o_None, mensaje).
    Si no hay internet, usa la copia local.
    """
    local = None
    if os.path.isfile(ruta_local):
        try:
            with open(ruta_local, "r", encoding="utf-8") as f:
                local = json.load(f)
        except Exception:
            local = None
    if not isinstance(local, dict):
        local = None

    try:
        remoto = _http_get_json(f"{URL_LISTADO_IMAGENES}?t={int(time.time())}", timeout=10)
        if not isinstance(remoto, dict) or not isinstance(remoto.get("plugins"), list):
            raise ValueError("formato de listado inválido")

        ver_remota = str(remoto.get("version") or "")
        ver_local = str(local.get("version") or "") if local else ""

        if local is None or ver_remota != ver_local:
            os.makedirs(os.path.dirname(ruta_local), exist_ok=True)
            with open(ruta_local, "w", encoding="utf-8") as f:
                json.dump(remoto, f, ensure_ascii=False, indent=2)
            return remoto, f"Listado de imágenes actualizado (versión {ver_remota})."
        return local, f"Listado de imágenes al día (versión {ver_local})."
    except Exception as e:
        if local is not None:
            return local, "Sin conexión: usando listado de imágenes local."
        return None, f"No se pudo obtener el listado de imágenes: {type(e).__name__}"


def preparar_entradas_listado(listado: dict) -> list[dict]:
    entradas = []
    for e in listado.get("plugins") or []:
        if not isinstance(e, dict):
            continue
        url = _sanitizar_url(str(e.get("imagen") or ""))
        if not url.startswith(("http://", "https://")):
            continue  # ignora marcadores tipo WEB o REEMPLAZAR_CON_URL_REAL
        nombre = str(e.get("nombre") or "")
        fabricante = str(e.get("fabricante") or "")
        entradas.append(
            {
                "nombre": nombre,
                "fabricante": fabricante,
                "imagen": url,
                "_n": _norm_clave(nombre),
                "_f": _norm_clave(fabricante),
            }
        )
    return entradas


def buscar_entrada_listado(plugin: dict, entradas: list[dict], cutoff: float = 0.9):
    """
    Busca la entrada del listado para un plugin. El nombre es el criterio principal.
    1) Nombre exacto: si hay una sola entrada, se usa sin revisar el fabricante.
       Si hay varias con el mismo nombre, se desempata por fabricante.
    2) Nombre aproximado (>= cutoff), solo entre entradas del mismo fabricante
       (o cualquiera, si el fabricante del plugin es desconocido).
    """
    nombre_n = _norm_clave(str(plugin.get("nombre") or ""))
    fab_n = _norm_clave(str(plugin.get("fabricante") or ""))
    if not nombre_n:
        return None

    fab_desconocido = fab_n in ("", "desconocido")

    # 1) Nombre exacto
    exactos = [e for e in entradas if e["_n"] == nombre_n]
    if len(exactos) == 1:
        return exactos[0]
    if len(exactos) > 1:
        # Varios fabricantes con el mismo nombre: desempatar por fabricante
        for e in exactos:
            if fab_desconocido or e["_f"] == fab_n:
                return e
        return None

    # 2) Nombre aproximado, solo entre entradas del mismo fabricante
    candidatos = [e for e in entradas if fab_desconocido or e["_f"] == fab_n]
    if not candidatos:
        return None
    por_nombre: dict[str, dict] = {}
    for e in candidatos:
        por_nombre.setdefault(e["_n"], e)
    cercanos = get_close_matches(nombre_n, list(por_nombre.keys()), n=1, cutoff=cutoff)
    return por_nombre[cercanos[0]] if cercanos else None


def _descargar_bytes(url: str, timeout: int = 12, max_bytes: int = 6 * 1024 * 1024) -> bytes:
    limpiar_variables_proxy()
    opener = build_opener(ProxyHandler({}))
    req = Request(
        _sanitizar_url(url),
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) RHAM-SCAN-VST/1.5",
            "Accept": "image/*",
        },
    )
    with opener.open(req, timeout=timeout) as resp:
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if ctype and not ctype.startswith("image/"):
            raise ValueError(f"El enlace no es una imagen ({ctype})")
        return resp.read(max_bytes)


def _a_rgb_sobre_fondo(im):
    """Convierte a RGB. Si hay transparencia, la pega sobre el color del panel."""
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        fondo = Image.new("RGBA", im.size, COLOR_FONDO_MINIATURA + (255,))
        fondo.alpha_composite(im)
        return fondo.convert("RGB")
    return im.convert("RGB")


def descargar_imagen_oficial(plugin: dict, url: str, dest_dir: str, forzar: bool = False) -> str:
    """
    Descarga la imagen, la normaliza y la guarda como PNG en la caché local.
    Con forzar=False reutiliza el archivo existente; con forzar=True siempre descarga.
    """
    if not PIL_DISPONIBLE:
        return ""
    os.makedirs(dest_dir, exist_ok=True)

    nombre = str(plugin.get("nombre") or "").strip()
    fabricante = str(plugin.get("fabricante") or "").strip()
    semilla = hashlib.md5(f"{nombre}|{fabricante}".encode("utf-8")).hexdigest()[:12]
    salida = os.path.join(dest_dir, f"oficial_{semilla}.png")

    if not forzar and os.path.isfile(salida):
        try:
            with Image.open(salida) as im:
                im.verify()
            return salida
        except Exception:
            try:
                os.remove(salida)
            except Exception:
                pass

    raw = _descargar_bytes(url)
    if not raw:
        return ""

    with Image.open(io.BytesIO(raw)) as im:
        im.load()
        rgb = _a_rgb_sobre_fondo(im)

    rgb.thumbnail((320, 200))
    tmp = salida + ".tmp"
    rgb.save(tmp, format="PNG")
    os.replace(tmp, salida)
    return salida


class RhamScanVstApp:
    CATEGORIAS = ["AUTO", "EQ", "DYN", "SPACE", "MOD", "SAT", "SYNTH", "UTIL", "OTRO"]

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_TITULO)
        self.root.geometry("1050x670")
        self.root.minsize(960, 580)
        self.root.configure(bg=COLOR_FONDO)
        self.root.after(10, self._centrar_ventana)

        self.portable_dir = obtener_directorio_portable()
        self.datos_dir = os.path.join(self.portable_dir, "datos")
        self.miniaturas_dir = os.path.join(self.datos_dir, "miniaturas")
        self.catalogo_path = os.path.join(self.datos_dir, "catalogo.json")
        self.config_path = os.path.join(self.datos_dir, "config_ia.json")
        self.imagenes_local_path = os.path.join(self.datos_dir, "imagenes_vst.json")

        os.makedirs(self.datos_dir, exist_ok=True)
        os.makedirs(self.miniaturas_dir, exist_ok=True)

        self.config_data = self._cargar_configuracion()
        self._aplicar_carpeta_miniaturas()

        self.plugins: list[dict] = []
        self.plugins_visibles: list[dict] = []
        self.ruta_a_plugin: dict[str, dict] = {}
        self.plugin_seleccionado: dict | None = None
        self._photo_cache = None
        self._ocupado = False

        self.columna_orden = "plugin"
        self.orden_ascendente = True

        self.var_busqueda = tk.StringVar()
        self.var_cat_filtro = tk.StringVar(value="TODAS")
        self.var_solo_fav = tk.BooleanVar(value=False)
        self.var_categoria_det = tk.StringVar(value="AUTO")
        self.var_daw_visible = tk.StringVar(value="")
        self.var_estado = tk.StringVar(value="Listo.")
        self.var_aviso = tk.StringVar(value="")

        self.var_busqueda.trace_add("write", lambda *_: self._refrescar_tabla())
        self.var_cat_filtro.trace_add("write", lambda *_: self._refrescar_tabla())

        self._construir_ui()
        self._refrescar_daw_ui()
        self._cargar_catalogo()
        if not os.path.isfile(self.catalogo_path):
            self._guardar_catalogo()
        self._refrescar_tabla()

        if self.config_data.get("escanear_al_iniciar"):
            self.root.after(200, lambda: self._escanear_rutas_configuradas(silencioso=True))
        # Al abrir la app, valida el listado de GitHub y descarga las imágenes que falten o cambiaron
        self.root.after(700, lambda: self._sincronizar_imagenes_listado(silencioso=True))

    def _centrar_ventana(self):
        self.root.update_idletasks()
        ancho = 1050
        alto = 670
        x = (self.root.winfo_screenwidth() - ancho) // 2
        y = (self.root.winfo_screenheight() - alto) // 2
        self.root.geometry(f"{ancho}x{alto}+{x}+{y}")

    @staticmethod
    def _es_error_cuota_o_servicio(err: Exception) -> bool:
        if isinstance(err, HTTPError):
            return err.code in (429, 500, 502, 503, 504)
        texto = str(err).lower()
        return "quota" in texto or "rate limit" in texto or "too many requests" in texto

    @staticmethod
    def _tiene_info_ia(plugin: dict, desc: str = "") -> bool:
        texto = (desc if desc else str(plugin.get("descripcion") or "")).strip()
        if not texto:
            return False
        if plugin.get("origen_descripcion") == "ia":
            return True
        if texto in TEXTOS_LOCALES_CONOCIDOS:
            return False
        fmt = str(plugin.get("formato") or "").strip()
        if fmt and texto == f"Plugin {fmt} para procesamiento o generación de audio en sesión.":
            return False
        return True

    def _refrescar_daw_ui(self):
        daw = str(self.config_data.get("daw_referencia") or "").strip()
        self.var_daw_visible.set(f"DAW: {daw}" if daw else "")

    def _aplicar_carpeta_miniaturas(self):
        ruta_cfg = str(self.config_data.get("carpeta_miniaturas") or "").strip()
        if not ruta_cfg:
            ruta_cfg = os.path.join(self.datos_dir, "miniaturas")
        elif not os.path.isabs(ruta_cfg):
            ruta_cfg = os.path.join(self.portable_dir, ruta_cfg)
        self.miniaturas_dir = ruta_cfg
        self.config_data["carpeta_miniaturas"] = self.miniaturas_dir
        os.makedirs(self.miniaturas_dir, exist_ok=True)

    def _cargar_configuracion(self) -> dict:
        cfg = {
            "rutas_escaneo": list(RUTAS_VST_DEFECTO),
            "carpeta_miniaturas": os.path.join(self.datos_dir, "miniaturas"),
            "daw_referencia": "",
            "escanear_al_iniciar": False,
            "proveedor_ia": "Groq",
            "api_key_ia": "",
            "modelo_ia": MODELO_GROQ_DEFECTO,
        }
        if os.path.isfile(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    rutas = data.get("rutas_escaneo")
                    if isinstance(rutas, list) and rutas:
                        cfg["rutas_escaneo"] = [str(r).strip() for r in rutas if str(r).strip()]
                    if str(data.get("carpeta_miniaturas") or "").strip():
                        cfg["carpeta_miniaturas"] = str(data.get("carpeta_miniaturas")).strip()
                    if "daw_referencia" in data:
                        cfg["daw_referencia"] = str(data.get("daw_referencia") or "").strip()
                    cfg["escanear_al_iniciar"] = bool(data.get("escanear_al_iniciar", False))
                    prov = str(data.get("proveedor_ia") or "").strip()
                    if prov in PROVEEDORES_IA:
                        cfg["proveedor_ia"] = prov
                    cfg["api_key_ia"] = str(data.get("api_key_ia") or "").strip()
                    mod = str(data.get("modelo_ia") or "").strip()
                    cfg["modelo_ia"] = mod or modelo_defecto_por_proveedor(cfg["proveedor_ia"])
            except Exception:
                pass
        return cfg

    def _guardar_configuracion(self):
        os.makedirs(self.datos_dir, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(self.config_data, f, ensure_ascii=False, indent=2)

    def _cargar_catalogo(self):
        self.plugins = []
        self.ruta_a_plugin = {}
        if not os.path.isfile(self.catalogo_path):
            return
        try:
            with open(self.catalogo_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            items = raw.get("plugins") if isinstance(raw, dict) else raw
            if not isinstance(items, list):
                return
            for p in items:
                if not isinstance(p, dict):
                    continue
                nombre = str(p.get("nombre") or "Plugin sin nombre")
                fabricante = str(p.get("fabricante") or "Desconocido")
                if fabricante.strip().lower() in CARPETAS_TECNICAS_IGNORAR:
                    fabricante = "Desconocido"
                if fabricante.strip().lower().endswith(EXTENSIONES_BUNDLE):
                    fabricante = "Desconocido"
                ruta = str(p.get("ruta") or "")
                cat = str(p.get("categoria") or "").strip().upper()
                if not cat or cat == "AUTO":
                    cat = categorizar_plugin_auto(nombre, fabricante, ruta)

                desc = str(p.get("descripcion") or "").strip()
                origen = str(p.get("origen_descripcion") or "").strip().lower()
                if not desc:
                    desc = regla_local_descripcion(
                        {"categoria": cat, "formato": str(p.get("formato") or "VST3")}
                    )
                    origen = "local"
                elif origen not in {"ia", "local"}:
                    origen = "ia" if self._tiene_info_ia({"formato": p.get("formato")}, desc) else "local"

                item = {
                    "nombre": nombre,
                    "fabricante": fabricante,
                    "categoria": cat,
                    "formato": str(p.get("formato") or "VST3"),
                    "arquitectura": str(p.get("arquitectura") or "64-bit"),
                    "ruta": ruta,
                    "favorito": bool(p.get("favorito", False)),
                    "miniatura": str(p.get("miniatura") or ""),
                    "imagen_url": str(p.get("imagen_url") or ""),
                    "descripcion": desc,
                    "origen_descripcion": origen,
                    "intentos_ia": int(p.get("intentos_ia") or 0),
                }
                self.plugins.append(item)
                clave = item["ruta"] or item["nombre"]
                self.ruta_a_plugin[clave] = item
        except Exception as e:
            self.var_estado.set(f"Error al leer catálogo: {e}")

    def _guardar_catalogo(self):
        os.makedirs(self.datos_dir, exist_ok=True)
        payload = {"version": "1.5", "plugins": self.plugins}
        with open(self.catalogo_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    def _construir_ui(self):
        top = tk.Frame(
            self.root,
            bg=COLOR_PANEL,
            padx=10,
            pady=7,
            highlightthickness=1,
            highlightbackground=COLOR_BORDE,
        )
        top.pack(fill=tk.X)

        frame_titulo = tk.Frame(top, bg=COLOR_PANEL)
        frame_titulo.pack(side=tk.LEFT)

        tk.Label(
            frame_titulo, text="RHAM SCAN VST", bg=COLOR_PANEL, fg=COLOR_INFO_IA, font=("Segoe UI", 11, "bold")
        ).pack(side=tk.LEFT)

        tk.Label(
            frame_titulo, text=" v1.5", bg=COLOR_PANEL, fg="#FFFFFF", font=("Segoe UI", 11, "bold")
        ).pack(side=tk.LEFT)

        tk.Button(
            top,
            text="ESCANEAR CARPETA",
            bg=COLOR_ACENTO,
            fg="#111111",
            activebackground="#FB923C",
            relief=tk.FLAT,
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=4,
            command=lambda: self._escanear_rutas_configuradas(silencioso=False),
        ).pack(side=tk.LEFT, padx=(10, 4))

        tk.Button(
            top,
            text="RESUMEN IA VST",
            bg="#1E2430",
            fg=COLOR_TEXTO,
            activebackground="#2A3140",
            relief=tk.FLAT,
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=4,
            command=self._sincronizar_descripciones_lotes,
        ).pack(side=tk.LEFT, padx=3)

        tk.Button(
            top,
            text="MINIATURAS UPGRADE",
            bg="#1E2430",
            fg=COLOR_TEXTO,
            activebackground="#2A3140",
            relief=tk.FLAT,
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=4,
            command=lambda: self._sincronizar_miniaturas_auto(silencioso=False),
        ).pack(side=tk.LEFT, padx=3)

        tk.Button(
            top,
            text="⚙ CONFIG",
            bg="#1E2430",
            fg=COLOR_TEXTO,
            activebackground="#2A3140",
            relief=tk.FLAT,
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=4,
            command=self._abrir_config,
        ).pack(side=tk.RIGHT)

        tk.Label(
            top,
            textvariable=self.var_daw_visible,
            bg=COLOR_PANEL,
            fg=COLOR_INFO_IA,
            font=("Segoe UI", 8, "bold"),
        ).pack(side=tk.RIGHT, padx=(6, 10))

        filtros = tk.Frame(self.root, bg=COLOR_FONDO, padx=12, pady=8)
        filtros.pack(fill=tk.X)

        tk.Label(filtros, text="Buscar:", bg=COLOR_FONDO, fg=COLOR_MUTED, font=("Segoe UI", 9)).pack(side=tk.LEFT)
        tk.Entry(
            filtros,
            textvariable=self.var_busqueda,
            bg=COLOR_PANEL,
            fg=COLOR_TEXTO,
            insertbackground=COLOR_TEXTO,
            relief=tk.FLAT,
            width=28,
        ).pack(side=tk.LEFT, padx=(6, 12), ipady=3)

        tk.Label(filtros, text="Categoría:", bg=COLOR_FONDO, fg=COLOR_MUTED, font=("Segoe UI", 9)).pack(
            side=tk.LEFT
        )
        combo_filtro = ttk.Combobox(
            filtros,
            textvariable=self.var_cat_filtro,
            values=["TODAS"] + self.CATEGORIAS,
            state="readonly",
            width=10,
        )
        combo_filtro.pack(side=tk.LEFT, padx=(6, 12))

        self.lbl_conteo = tk.Label(
            filtros,
            text="CATÁLOGO - 0 MOSTRADOS / 0 DETECTADOS",
            bg=COLOR_FONDO,
            fg=COLOR_MUTED,
            font=("Segoe UI", 9, "bold"),
        )
        self.lbl_conteo.pack(side=tk.RIGHT)

        cuerpo = tk.Frame(self.root, bg=COLOR_FONDO, padx=12)
        cuerpo.pack(fill=tk.BOTH, expand=True)

        tabla_frame = tk.Frame(cuerpo, bg=COLOR_PANEL, highlightthickness=1, highlightbackground=COLOR_BORDE)
        tabla_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))

        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Rham.Treeview",
            background=COLOR_PANEL,
            foreground=COLOR_TEXTO,
            fieldbackground=COLOR_PANEL,
            bordercolor=COLOR_BORDE,
            darkcolor=COLOR_PANEL,
            lightcolor=COLOR_PANEL,
            borderwidth=0,
            rowheight=26,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Rham.Treeview.Heading",
            background="#1C212B",
            foreground=COLOR_TEXTO,
            bordercolor=COLOR_BORDE,
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Rham.Treeview.Heading",
            background=[("pressed", COLOR_ACENTO), ("active", "#2A3344")],
            foreground=[("pressed", "#111111"), ("active", "#FFFFFF")],
        )
        style.map(
            "Rham.Treeview",
            background=[("selected", "#273042")],
            foreground=[("selected", "#FFFFFF")],
        )

        cols = ("plugin", "fabricante", "categoria", "formato", "resumen")
        self.tabla = ttk.Treeview(tabla_frame, columns=cols, show="headings", style="Rham.Treeview")
        self.tabla.heading("plugin", text="PLUGIN VST ▲", command=lambda: self._ordenar_por_columna("plugin"))
        self.tabla.heading("fabricante", text="FABRICANTE", command=lambda: self._ordenar_por_columna("fabricante"))
        self.tabla.heading("categoria", text="CATEGORÍA", command=lambda: self._ordenar_por_columna("categoria"))
        self.tabla.heading("formato", text="FORMATO", command=lambda: self._ordenar_por_columna("formato"))
        self.tabla.heading("resumen", text="RESUMEN", command=lambda: self._ordenar_por_columna("resumen"))

        self.tabla.column("plugin", width=250, anchor=tk.W)
        self.tabla.column("fabricante", width=165, anchor=tk.W)
        self.tabla.column("categoria", width=100, anchor=tk.CENTER)
        self.tabla.column("formato", width=85, anchor=tk.CENTER)
        self.tabla.column("resumen", width=85, anchor=tk.CENTER)

        scroll_y = ttk.Scrollbar(tabla_frame, orient=tk.VERTICAL, command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=scroll_y.set)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.tabla.pack(fill=tk.BOTH, expand=True)
        self.tabla.bind("<<TreeviewSelect>>", self._on_seleccion_tabla)
        # Filas con descripción de IA: mismo azul que "Formato: VST3 · Arq: 64-bit"
        self.tabla.tag_configure("ia", foreground=COLOR_INFO_IA)

        inspector = tk.Frame(
            cuerpo,
            bg=COLOR_PANEL,
            width=310,
            padx=14,
            pady=12,
            highlightthickness=1,
            highlightbackground=COLOR_BORDE,
        )
        inspector.pack(side=tk.RIGHT, fill=tk.Y)
        inspector.pack_propagate(False)

        tk.Label(
            inspector,
            text="VISTA PREVIA DEL PLUGIN",
            bg=COLOR_PANEL,
            fg=COLOR_ACENTO,
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor=tk.W)

        marco_img = tk.Frame(inspector, bg="#101318", height=150, highlightthickness=1, highlightbackground=COLOR_BORDE)
        marco_img.pack(fill=tk.X, pady=(8, 10))
        marco_img.pack_propagate(False)

        self.lbl_preview_img = tk.Label(
            marco_img,
            text="Imagen No Disponible",
            bg="#101318",
            fg=COLOR_MUTED,
            font=("Segoe UI", 9),
        )
        self.lbl_preview_img.pack(fill=tk.BOTH, expand=True)

        self.lbl_det_nombre = tk.Label(
            inspector,
            text="Selecciona un plugin",
            bg=COLOR_PANEL,
            fg=COLOR_TEXTO,
            font=("Segoe UI", 11, "bold"),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=280,
        )
        self.lbl_det_nombre.pack(fill=tk.X)

        self.lbl_det_fabricante = tk.Label(
            inspector,
            text="Fabricante: -",
            bg=COLOR_PANEL,
            fg=COLOR_MUTED,
            font=("Segoe UI", 9),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=280,
        )
        self.lbl_det_fabricante.pack(fill=tk.X, pady=(2, 4))

        self.lbl_det_descripcion = tk.Label(
            inspector,
            text="",
            bg=COLOR_PANEL,
            fg="#FFFFFF",
            font=("Segoe UI", 9, "italic"),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=280,
        )
        self.lbl_det_descripcion.pack(fill=tk.X, pady=(0, 6))

        self.lbl_det_meta = tk.Label(
            inspector,
            text="Formato: - · Arq: -",
            bg=COLOR_PANEL,
            fg="#38BDF8",
            font=("Segoe UI", 9, "bold"),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=280,
        )
        self.lbl_det_meta.pack(fill=tk.X, pady=(0, 10))

        tk.Label(
            inspector,
            text="CATEGORÍA ASIGNADA",
            bg=COLOR_PANEL,
            fg=COLOR_MUTED,
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor=tk.W)

        self.combo_cat_det = ttk.Combobox(
            inspector,
            textvariable=self.var_categoria_det,
            values=self.CATEGORIAS,
            state="readonly",
        )
        self.combo_cat_det.pack(fill=tk.X, pady=(4, 10))
        self.combo_cat_det.bind("<<ComboboxSelected>>", self._on_cambiar_categoria_det)

        self.btn_fav = tk.Button(
            inspector,
            text="☆ MARCAR FAVORITO",
            bg="#1E2430",
            fg=COLOR_DESCRIPCION,
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
            pady=6,
            command=self._toggle_favorito,
        )
        self.btn_fav.pack(fill=tk.X, pady=(0, 10))

        self.lbl_det_ruta = tk.Label(
            inspector,
            text="",
            bg=COLOR_PANEL,
            fg=COLOR_MUTED,
            font=("Segoe UI", 8),
            anchor=tk.W,
            justify=tk.LEFT,
            wraplength=280,
        )
        self.lbl_det_ruta.pack(fill=tk.X)

        # Barra inferior: controles a la izquierda, estado a la derecha
        bottom = tk.Frame(self.root, bg=COLOR_FONDO, padx=12, pady=8)
        bottom.pack(fill=tk.X)

        tk.Checkbutton(
            bottom,
            text="★ FAV",
            variable=self.var_solo_fav,
            command=self._refrescar_tabla,
            bg=COLOR_FONDO,
            fg=COLOR_DESCRIPCION,
            selectcolor=COLOR_PANEL,
            activebackground=COLOR_FONDO,
            activeforeground=COLOR_DESCRIPCION,
            font=("Segoe UI", 8, "bold"),
        ).pack(side=tk.LEFT, padx=(0, 12))

        tk.Button(
            bottom,
            text="EXPORTAR TXT",
            bg="#1E2430",
            fg=COLOR_TEXTO,
            activebackground="#2A3140",
            relief=tk.FLAT,
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=4,
            command=self._exportar_reporte_txt,
        ).pack(side=tk.LEFT, padx=3)

        tk.Button(
            bottom,
            text="REINICIAR IA",
            bg="#1E2430",
            fg=COLOR_TEXTO,
            relief=tk.FLAT,
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=4,
            command=self._reiniciar_ia,
        ).pack(side=tk.LEFT, padx=3)

        tk.Button(
            bottom,
            text="RESET CATÁLOGO",
            bg="#1E2430",
            fg=COLOR_ERROR,
            relief=tk.FLAT,
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=4,
            command=self._reiniciar_catalogo_completo,
        ).pack(side=tk.LEFT, padx=3)

        frame_estado = tk.Frame(bottom, bg=COLOR_FONDO)
        frame_estado.pack(side=tk.RIGHT)

        tk.Label(
            frame_estado,
            textvariable=self.var_estado,
            bg=COLOR_FONDO,
            fg=COLOR_MUTED,
            font=("Segoe UI", 9),
            anchor=tk.E,
        ).pack(anchor=tk.E)

        tk.Label(
            frame_estado,
            textvariable=self.var_aviso,
            bg=COLOR_FONDO,
            fg=COLOR_ERROR,
            font=("Segoe UI", 9, "bold"),
            anchor=tk.E,
        ).pack(anchor=tk.E)

    def _ordenar_por_columna(self, col: str):
        if self.columna_orden == col:
            self.orden_ascendente = not self.orden_ascendente
        else:
            self.columna_orden = col
            self.orden_ascendente = True

        titulos_base = {
            "plugin": "PLUGIN VST",
            "fabricante": "FABRICANTE",
            "categoria": "CATEGORÍA",
            "formato": "FORMATO",
            "resumen": "RESUMEN",
        }
        flecha = " ▲" if self.orden_ascendente else " ▼"
        for k, texto_base in titulos_base.items():
            self.tabla.heading(k, text=f"{texto_base}{flecha}" if k == col else texto_base)

        self._refrescar_tabla()

    def _refrescar_tabla(self):
        texto = self.var_busqueda.get().strip().lower()
        cat_filtro = self.var_cat_filtro.get()
        solo_fav = self.var_solo_fav.get()

        filtrados = []
        for p in self.plugins:
            if solo_fav and not p.get("favorito"):
                continue
            if cat_filtro != "TODAS" and p.get("categoria") != cat_filtro:
                continue
            if texto:
                haystack = (
                    f"{p.get('nombre','')} {p.get('fabricante','')} "
                    f"{p.get('categoria','')} {p.get('descripcion','')}".lower()
                )
                if texto not in haystack:
                    continue
            filtrados.append(p)

        clave_mapa = {
            "plugin": lambda x: str(x.get("nombre") or "").lower(),
            "fabricante": lambda x: str(x.get("fabricante") or "").lower(),
            "categoria": lambda x: str(x.get("categoria") or "").lower(),
            "formato": lambda x: str(x.get("formato") or "").lower(),
            "resumen": lambda x: "1" if self._tiene_info_ia(x) else "0",
        }
        key_fn = clave_mapa.get(self.columna_orden, clave_mapa["plugin"])
        filtrados.sort(key=key_fn, reverse=not self.orden_ascendente)

        self.plugins_visibles = filtrados
        self.tabla.delete(*self.tabla.get_children())
        for idx, p in enumerate(filtrados):
            estrella = "★ " if p.get("favorito") else ""
            nombre_mostrar = f"{estrella}{p.get('nombre', '')}"
            tiene_ia = self._tiene_info_ia(p)
            estado_resumen = "OK" if tiene_ia else ""
            tags = ("ia",) if tiene_ia else ()
            self.tabla.insert(
                "",
                tk.END,
                iid=str(idx),
                values=(
                    nombre_mostrar,
                    p.get("fabricante", "Desconocido"),
                    p.get("categoria", "OTRO"),
                    p.get("formato", "VST3"),
                    estado_resumen,
                ),
                tags=tags,
            )

        self.lbl_conteo.config(text=f"CATÁLOGO - {len(filtrados)} MOSTRADOS / {len(self.plugins)} DETECTADOS")

    def _on_seleccion_tabla(self, _event=None):
        sel = self.tabla.selection()
        if not sel:
            return
        try:
            idx = int(sel[0])
        except ValueError:
            return
        if idx < 0 or idx >= len(self.plugins_visibles):
            return
        plugin = self.plugins_visibles[idx]
        self.plugin_seleccionado = plugin
        self._mostrar_inspector(plugin)

    def _mostrar_inspector(self, plugin: dict):
        self.lbl_det_nombre.config(text=plugin.get("nombre") or "Sin nombre")
        self.lbl_det_fabricante.config(text=f"Fabricante: {plugin.get('fabricante') or 'Desconocido'}")

        desc = str(plugin.get("descripcion") or "").strip()
        if not desc:
            desc = regla_local_descripcion(plugin)
            plugin["descripcion"] = desc
            plugin["origen_descripcion"] = "local"

        tiene_ia = self._tiene_info_ia(plugin, desc)
        color_desc = COLOR_DESCRIPCION if tiene_ia else "#FFFFFF"
        tamano_fuente = 11 if tiene_ia else 9
        self.lbl_det_descripcion.config(
            text=desc,
            fg=color_desc,
            font=("Segoe UI", tamano_fuente, "italic"),
        )

        fmt = plugin.get("formato") or "VST3"
        arq = plugin.get("arquitectura") or "64-bit"
        self.lbl_det_meta.config(text=f"Formato: {fmt} · Arq: {arq}")

        self.var_categoria_det.set(plugin.get("categoria") or "OTRO")
        self.btn_fav.config(text="★ EN FAVORITOS" if plugin.get("favorito") else "☆ MARCAR FAVORITO")
        self.lbl_det_ruta.config(text=plugin.get("ruta") or "")
        self._cargar_imagen_preview(plugin.get("miniatura") or "")

    def _cargar_imagen_preview(self, ruta_img: str):
        self._photo_cache = None
        if not PIL_DISPONIBLE or not ruta_img or not os.path.isfile(ruta_img):
            self.lbl_preview_img.config(image="", text="Imagen No Disponible")
            return
        try:
            with Image.open(ruta_img) as im:
                copia = im.copy()
                copia.thumbnail((275, 140))
                self._photo_cache = ImageTk.PhotoImage(copia)
                self.lbl_preview_img.config(image=self._photo_cache, text="")
        except Exception:
            self.lbl_preview_img.config(image="", text="Imagen No Disponible")

    def _on_cambiar_categoria_det(self, _event=None):
        if not self.plugin_seleccionado:
            return
        nueva_cat = self.var_categoria_det.get()
        desc_actual = str(self.plugin_seleccionado.get("descripcion") or "").strip()
        self.plugin_seleccionado["categoria"] = nueva_cat
        if not self._tiene_info_ia(self.plugin_seleccionado, desc_actual):
            self.plugin_seleccionado["descripcion"] = regla_local_descripcion(self.plugin_seleccionado)
            self.plugin_seleccionado["origen_descripcion"] = "local"
            self._mostrar_inspector(self.plugin_seleccionado)
        self._guardar_catalogo()
        self._refrescar_tabla()

    def _toggle_favorito(self):
        if not self.plugin_seleccionado:
            return
        self.plugin_seleccionado["favorito"] = not bool(self.plugin_seleccionado.get("favorito"))
        self._mostrar_inspector(self.plugin_seleccionado)
        self._guardar_catalogo()
        self._refrescar_tabla()

    def _escanear_rutas_configuradas(self, silencioso: bool = False):
        if self._ocupado:
            return
        rutas = list(self.config_data.get("rutas_escaneo") or RUTAS_VST_DEFECTO)
        rutas_existentes = [r for r in rutas if r and os.path.isdir(r)]

        if not rutas_existentes:
            self._guardar_catalogo()
            self._refrescar_tabla()
            msg = "No se encontraron carpetas VST existentes en las rutas configuradas."
            self.var_estado.set(msg)
            if not silencioso:
                messagebox.showinfo(APP_TITULO, msg)
            return

        nuevos = 0
        for carpeta in rutas_existentes:
            for root_dir, _dirs, files in os.walk(carpeta):
                for fname in files:
                    low = fname.lower()
                    if low.endswith(".vst3") or low.endswith(".dll"):
                        ruta_full = os.path.join(root_dir, fname)
                        if ruta_full in self.ruta_a_plugin:
                            continue
                        nombre_base = os.path.splitext(fname)[0]
                        fabricante = detectar_fabricante_limpio(ruta_full, carpeta)
                        formato = "VST3" if low.endswith(".vst3") else "VST2"
                        categoria = categorizar_plugin_auto(nombre_base, fabricante, ruta_full)
                        item = {
                            "nombre": nombre_base,
                            "fabricante": fabricante,
                            "categoria": categoria,
                            "formato": formato,
                            "arquitectura": "64-bit",
                            "ruta": ruta_full,
                            "favorito": False,
                            "miniatura": "",
                            "imagen_url": "",
                            "descripcion": "",
                            "origen_descripcion": "local",
                            "intentos_ia": 0,
                        }
                        item["descripcion"] = regla_local_descripcion(item)
                        self.plugins.append(item)
                        self.ruta_a_plugin[ruta_full] = item
                        nuevos += 1

        self._guardar_catalogo()
        self._refrescar_tabla()
        self.var_estado.set(
            f"Escaneo completado ({len(rutas_existentes)} ruta(s)): {nuevos} plugin(s) nuevo(s)."
        )
        # Después de escanear, busca imagen oficial para los plugins nuevos o cambiados
        self.root.after(100, lambda: self._sincronizar_imagenes_listado(silencioso=True))

    def _sincronizar_descripciones_lotes(self):
        if self._ocupado:
            return

        proveedor = str(self.config_data.get("proveedor_ia") or "Groq").strip()
        api_key = str(self.config_data.get("api_key_ia") or "").strip()
        modelo = str(self.config_data.get("modelo_ia") or modelo_defecto_por_proveedor(proveedor)).strip()
        if not api_key:
            messagebox.showwarning(
                APP_TITULO,
                "Configura primero el proveedor, tu API Key y el modelo en ⚙ CONFIG para usar RESUMEN IA VST.",
            )
            return

        def _pendientes():
            return [
                p
                for p in self.plugins
                if not self._tiene_info_ia(p, str(p.get("descripcion") or "").strip())
                and int(p.get("intentos_ia") or 0) < MAX_INTENTOS_IA
            ]

        pendientes = _pendientes()
        if not pendientes:
            messagebox.showinfo(
                APP_TITULO,
                "No quedan plugins pendientes.\nLos que no tienen resumen ya agotaron sus "
                f"{MAX_INTENTOS_IA} intentos de IA. Usa REINICIAR IA si quieres volver a intentarlos.",
            )
            return

        pendientes.sort(
            key=lambda p: (
                str(p.get("fabricante") or "").strip().lower(),
                str(p.get("nombre") or "").strip().lower(),
            )
        )
        lote = pendientes[:TAMANO_LOTE_IA]

        self._ocupado = True
        self.var_aviso.set("")
        estado = {"mensaje": "", "aviso": ""}

        def worker():
            actualizados = 0
            try:
                self.root.after(
                    0,
                    lambda n=len(lote): self.var_estado.set(
                        f"RESUMEN IA VST ({proveedor}): consultando {n} plugins..."
                    ),
                )
                try:
                    res = describir_lote_ia(lote, proveedor=proveedor, api_key=api_key, modelo=modelo)
                except Exception as err:
                    estado["mensaje"] = f"Aviso: {err}. No se consumió ningún intento."
                    if self._es_error_cuota_o_servicio(err):
                        estado["aviso"] = "Espera unos minutos antes de volver a pulsar RESUMEN IA VST."
                    return

                if not res:
                    estado["mensaje"] = (
                        "La IA no devolvió JSON válido. No se consumió ningún intento; vuelve a pulsar."
                    )
                    return

                for p in lote:
                    p["intentos_ia"] = int(p.get("intentos_ia") or 0) + 1

                for p in lote:
                    clave = str(p.get("ruta") or p.get("nombre") or "")
                    if clave in res and res[clave]:
                        p["descripcion"] = res[clave]
                        p["origen_descripcion"] = "local" if res[clave] == FALLBACK_HONESTO else "ia"
                        if p["origen_descripcion"] == "ia":
                            actualizados += 1
                    elif not str(p.get("descripcion") or "").strip():
                        p["descripcion"] = regla_local_descripcion(p)
                        p["origen_descripcion"] = "local"
            finally:
                def finalizar():
                    self._ocupado = False
                    self._guardar_catalogo()
                    self._refrescar_tabla()
                    if self.plugin_seleccionado:
                        self._mostrar_inspector(self.plugin_seleccionado)
                    if estado["mensaje"]:
                        self.var_estado.set(estado["mensaje"])
                    else:
                        restantes = len(_pendientes())
                        self.var_estado.set(
                            f"RESUMEN IA VST: {actualizados} actualizado(s). "
                            f"Pendientes: {restantes}. Pulsa de nuevo para el siguiente bloque."
                        )
                    self.var_aviso.set(estado.get("aviso", ""))

                self.root.after(0, finalizar)

        threading.Thread(target=worker, daemon=True).start()

    def _sincronizar_miniaturas_auto(self, silencioso: bool = False):
        # MINIATURAS UPGRADE: usa el listado oficial de GitHub
        self._sincronizar_imagenes_listado(silencioso=silencioso)

    @staticmethod
    def _necesita_actualizar_imagen(plugin: dict, entrada: dict) -> bool:
        """
        Un plugin necesita descarga si:
        - no tiene archivo de imagen oficial en disco, o
        - la URL del listado cambió desde la última descarga.
        """
        ruta = str(plugin.get("miniatura") or "")
        tiene_archivo = os.path.basename(ruta).startswith("oficial_") and os.path.isfile(ruta)
        url_cambio = str(plugin.get("imagen_url") or "") != entrada["imagen"]
        return (not tiene_archivo) or url_cambio

    def _sincronizar_imagenes_listado(self, silencioso: bool = False):
        if self._ocupado:
            return
        if not PIL_DISPONIBLE:
            if not silencioso:
                messagebox.showwarning(APP_TITULO, "Pillow (PIL) no está instalado para procesar imágenes.")
            return

        self._ocupado = True

        def worker():
            descargadas = 0
            total = 0
            try:
                listado, msg_listado = sincronizar_listado_github(self.imagenes_local_path)
                self.root.after(0, lambda m=msg_listado: self.var_estado.set(m))
                if listado is None:
                    return

                entradas = preparar_entradas_listado(listado)

                # Revisa TODOS los plugins, no solo los que no tienen imagen
                trabajo = []
                for p in self.plugins:
                    ent = buscar_entrada_listado(p, entradas)
                    if ent and self._necesita_actualizar_imagen(p, ent):
                        trabajo.append((p, ent))
                total = len(trabajo)

                for i, (p, ent) in enumerate(trabajo, start=1):
                    self.root.after(
                        0,
                        lambda cur=i, tot=total, nom=p.get("nombre", ""): self.var_estado.set(
                            f"Imagen oficial ({cur}/{tot}): {nom}"
                        ),
                    )
                    try:
                        ruta = descargar_imagen_oficial(p, ent["imagen"], self.miniaturas_dir, forzar=True)
                        if ruta:
                            p["miniatura"] = ruta
                            p["imagen_url"] = ent["imagen"]
                            descargadas += 1
                    except Exception:
                        continue  # conserva la URL anterior; se reintenta en el siguiente uso
                    if descargadas and descargadas % 10 == 0:
                        self.root.after(0, self._guardar_catalogo)
            except Exception as e:
                self.root.after(0, lambda err=e: self.var_estado.set(f"Error al sincronizar imágenes: {err}"))
            finally:
                def finalizar():
                    self._ocupado = False
                    self._guardar_catalogo()
                    self._refrescar_tabla()
                    if self.plugin_seleccionado:
                        self._mostrar_inspector(self.plugin_seleccionado)
                    self.var_estado.set(
                        f"Imágenes oficiales: {descargadas} actualizada(s) de {total} pendiente(s)."
                    )

                self.root.after(0, finalizar)

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _formatear_celda_txt(texto: str, max_len: int) -> str:
        limpio = str(texto or "").strip()
        if len(limpio) > max_len:
            if max_len > 1:
                return limpio[: max_len - 1] + "…"
            return limpio[:max_len]
        return limpio

    def _exportar_reporte_txt(self):
        lista = self.plugins_visibles if self.plugins_visibles else self.plugins
        if not lista:
            messagebox.showinfo(APP_TITULO, "No hay plugins para exportar.")
            return

        ruta_salida = filedialog.asksaveasfilename(
            parent=self.root,
            title="Exportar reporte de inventario VST",
            initialdir=self.portable_dir,
            initialfile="reporte_inventario_vst.txt",
            defaultextension=".txt",
            filetypes=[("Archivo de texto", "*.txt"), ("Todos los archivos", "*.*")],
        )
        if not ruta_salida:
            return

        en_cache = 0
        pendientes_mini = 0
        for p in lista:
            mini = str(p.get("miniatura") or "").strip()
            if mini and os.path.isfile(mini):
                en_cache += 1
            else:
                pendientes_mini += 1

        fecha_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        so_info = f"{platform.system()} {platform.release()} ({platform.machine() or 'x64'})"
        daw_ref = str(self.config_data.get("daw_referencia") or "").strip()

        por_categoria: dict[str, list[dict]] = {}
        for p in lista:
            cat = str(p.get("categoria") or "OTRO").strip().upper() or "OTRO"
            por_categoria.setdefault(cat, []).append(p)

        lineas = [
            "=" * 78,
            "RHAM SCAN VST - REPORTE DE INVENTARIO DE PLUGINS",
            "=" * 78,
            f"Fecha de exportación: {fecha_utc}",
            f"Total de plugins catalogados: {len(lista)}",
            f"Miniaturas en caché local: {en_cache} | Miniaturas pendientes (offline): {pendientes_mini}",
            f"Sistema operativo: {so_info}",
        ]
        if daw_ref:
            lineas.append(f"DAW de referencia: {daw_ref}")
        lineas.append("=" * 78)
        lineas.append("")

        for cat in sorted(por_categoria.keys()):
            grupo = sorted(por_categoria[cat], key=lambda x: str(x.get("nombre") or "").lower())
            lineas.append(f"[ {cat} ] ({len(grupo)} plugins)")
            lineas.append("-" * 78)

            filas_prep = []
            max_nom = 10
            max_fab = 10
            for p in grupo:
                nom_raw = str(p.get("nombre") or "Plugin sin nombre")
                fab_raw = str(p.get("fabricante") or "Desconocido")
                if fab_raw.strip().lower() in CARPETAS_TECNICAS_IGNORAR:
                    fab_raw = "Desconocido"
                nom = self._formatear_celda_txt(nom_raw, 42)
                fab = self._formatear_celda_txt(fab_raw, 24)
                fmt = str(p.get("formato") or "VST3")
                arq = str(p.get("arquitectura") or "64-bit")
                mini = str(p.get("miniatura") or "").strip()
                estado_mini = "En caché" if (mini and os.path.isfile(mini)) else "Pendiente"
                max_nom = max(max_nom, len(nom))
                max_fab = max(max_fab, len(fab))
                filas_prep.append((nom, fab, f"{fmt} ({arq})", estado_mini))

            for (nom, fab, fmt_arq, estado_mini), p in zip(filas_prep, grupo):
                desc = str(p.get("descripcion") or "").strip()
                linea = (
                    f"- {nom.ljust(max_nom)} | {fab.ljust(max_fab)} | {fmt_arq:<14} | [Miniatura: {estado_mini}]"
                )
                if desc and p.get("origen_descripcion") == "ia":
                    linea += f" | {desc}"
                lineas.append(linea)

        try:
            with open(ruta_salida, "w", encoding="utf-8") as f:
                f.write("\n".join(lineas))
            self.var_estado.set(f"Reporte TXT exportado: {os.path.basename(ruta_salida)} ({len(lista)} plugins).")
            messagebox.showinfo(APP_TITULO, f"Reporte exportado correctamente en:\n{ruta_salida}")
        except Exception as e:
            self.var_estado.set(f"Error al exportar TXT: {e}")
            messagebox.showerror(APP_TITULO, f"No se pudo guardar el reporte TXT:\n{e}")

    def _limpiar_miniaturas_huerfanas(self, carpeta_objetivo: str, lbl_resultado: tk.Label):
        os.makedirs(carpeta_objetivo, exist_ok=True)
        referenciadas = {
            os.path.normcase(os.path.abspath(str(p.get("miniatura") or "")))
            for p in self.plugins
            if str(p.get("miniatura") or "").strip()
        }
        eliminadas = 0
        try:
            for fname in os.listdir(carpeta_objetivo):
                ruta_full = os.path.join(carpeta_objetivo, fname)
                if os.path.isfile(ruta_full):
                    if os.path.normcase(os.path.abspath(ruta_full)) not in referenciadas:
                        try:
                            os.remove(ruta_full)
                            eliminadas += 1
                        except Exception:
                            pass
            lbl_resultado.config(text=f"Huérfanas eliminadas: {eliminadas}", fg=COLOR_EXITO)
        except Exception as e:
            lbl_resultado.config(text=f"Error al limpiar: {e}", fg=COLOR_ERROR)

    def _confirmar_accion(self, titulo: str, texto: str) -> bool:
        resultado = {"ok": False}

        win = tk.Toplevel(self.root)
        win.title(titulo)
        win.configure(bg=COLOR_PANEL)
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        tk.Label(
            win,
            text=titulo,
            bg=COLOR_PANEL,
            fg=COLOR_ACENTO,
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor=tk.W, padx=18, pady=(14, 6))

        tk.Label(
            win,
            text=texto,
            bg=COLOR_PANEL,
            fg=COLOR_TEXTO,
            font=("Segoe UI", 9),
            justify=tk.LEFT,
            wraplength=440,
        ).pack(anchor=tk.W, padx=18, pady=(0, 14))

        footer = tk.Frame(win, bg=COLOR_PANEL)
        footer.pack(fill=tk.X, padx=18, pady=(0, 14))

        def aceptar():
            resultado["ok"] = True
            win.destroy()

        def cancelar():
            win.destroy()

        tk.Button(
            footer,
            text="CANCELAR",
            bg="#1E2430",
            fg=COLOR_TEXTO,
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
            padx=14,
            pady=6,
            command=cancelar,
        ).pack(side=tk.RIGHT, padx=(8, 0))

        tk.Button(
            footer,
            text="ACEPTAR",
            bg=COLOR_ACENTO,
            fg="#111111",
            activebackground="#FB923C",
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
            padx=14,
            pady=6,
            command=aceptar,
        ).pack(side=tk.RIGHT)

        win.bind("<Escape>", lambda _e: cancelar())
        win.wait_window()
        return resultado["ok"]

    def _reiniciar_ia(self):
        if self._ocupado:
            return
        texto = (
            "Qué hace: pone en 0 los intentos de IA de todos los plugins.\n\n"
            "Las descripciones actuales NO se borran.\n\n"
            "La próxima vez que pulses RESUMEN IA VST, los plugins que aún tienen "
            "texto de respaldo volverán a consultarse, hasta 2 pasadas cada uno."
        )
        if not self._confirmar_accion("REINICIAR IA", texto):
            return
        for p in self.plugins:
            p["intentos_ia"] = 0
        self._guardar_catalogo()
        self._refrescar_tabla()
        self.var_estado.set("Intentos de IA reiniciados.")

    def _reiniciar_catalogo_completo(self):
        if self._ocupado:
            return
        texto = (
            "Qué hace: borra TODO el catálogo (catalogo.json).\n\n"
            "Se perderán favoritos, categorías editadas, descripciones "
            "y las asignaciones de miniatura.\n\n"
            "Las imágenes guardadas en disco no se borran. "
            "Después tendrás que pulsar ESCANEAR CARPETA."
        )
        if not self._confirmar_accion("RESET CATÁLOGO", texto):
            return
        self.plugins = []
        self.ruta_a_plugin = {}
        self.plugins_visibles = []
        self.plugin_seleccionado = None
        self.lbl_det_nombre.config(text="Selecciona un plugin")
        self.lbl_det_fabricante.config(text="Fabricante: -")
        self.lbl_det_descripcion.config(text="")
        self._guardar_catalogo()
        self._refrescar_tabla()
        self.var_estado.set("Catálogo reiniciado. Pulsa ESCANEAR CARPETA.")

    def _abrir_config(self):
        win = tk.Toplevel(self.root)
        win.title(f"{APP_TITULO} - Configuración")
        win.geometry("700x620")
        win.minsize(640, 560)
        win.configure(bg=COLOR_PANEL)
        win.transient(self.root)
        win.grab_set()

        tk.Label(
            win,
            text="CONFIGURACIÓN DEL PORTABLE",
            bg=COLOR_PANEL,
            fg=COLOR_DAW,
            font=("Segoe UI", 13, "bold"),
        ).pack(anchor=tk.W, padx=18, pady=(12, 8))

        tk.Label(
            win,
            text="Rutas de escaneo VST:",
            bg=COLOR_PANEL,
            fg=COLOR_TEXTO,
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor=tk.W, padx=18)

        frame_rutas = tk.Frame(win, bg=COLOR_PANEL)
        frame_rutas.pack(fill=tk.X, padx=18, pady=(4, 10))

        listbox_rutas = tk.Listbox(
            frame_rutas,
            bg="#101318",
            fg=COLOR_TEXTO,
            selectbackground="#273042",
            relief=tk.FLAT,
            height=4,
            font=("Segoe UI", 9),
        )
        listbox_rutas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))
        for r in self.config_data.get("rutas_escaneo") or RUTAS_VST_DEFECTO:
            listbox_rutas.insert(tk.END, r)

        btns_rutas = tk.Frame(frame_rutas, bg=COLOR_PANEL)
        btns_rutas.pack(side=tk.RIGHT, fill=tk.Y)

        def anadir_ruta():
            carpeta = filedialog.askdirectory(parent=win, title="Seleccionar carpeta VST")
            if carpeta:
                listbox_rutas.insert(tk.END, carpeta)

        def quitar_ruta():
            sel = listbox_rutas.curselection()
            if sel:
                listbox_rutas.delete(sel[0])

        tk.Button(
            btns_rutas,
            text="+ AÑADIR",
            bg="#1E2430",
            fg=COLOR_TEXTO,
            relief=tk.FLAT,
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=5,
            command=anadir_ruta,
        ).pack(fill=tk.X, pady=(0, 4))

        tk.Button(
            btns_rutas,
            text="- QUITAR",
            bg="#1E2430",
            fg=COLOR_TEXTO,
            relief=tk.FLAT,
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=5,
            command=quitar_ruta,
        ).pack(fill=tk.X)

        tk.Label(
            win,
            text="Carpeta de caché local de miniaturas:",
            bg=COLOR_PANEL,
            fg=COLOR_TEXTO,
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor=tk.W, padx=18)

        frame_mini = tk.Frame(win, bg=COLOR_PANEL)
        frame_mini.pack(fill=tk.X, padx=18, pady=(4, 10))

        var_mini_dir = tk.StringVar(value=str(self.config_data.get("carpeta_miniaturas") or self.miniaturas_dir))
        tk.Entry(
            frame_mini,
            textvariable=var_mini_dir,
            bg="#101318",
            fg=COLOR_TEXTO,
            insertbackground=COLOR_TEXTO,
            relief=tk.FLAT,
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8), ipady=4)

        def examinar_mini():
            carpeta = filedialog.askdirectory(parent=win, title="Seleccionar carpeta de miniaturas")
            if carpeta:
                var_mini_dir.set(carpeta)

        tk.Button(
            frame_mini,
            text="EXAMINAR...",
            bg="#1E2430",
            fg=COLOR_TEXTO,
            relief=tk.FLAT,
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=4,
            command=examinar_mini,
        ).pack(side=tk.RIGHT)

        tk.Label(
            win,
            text="DAW de referencia (opcional, dejar en blanco para reporte neutral):",
            bg=COLOR_PANEL,
            fg=COLOR_TEXTO,
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor=tk.W, padx=18)

        var_daw = tk.StringVar(value=str(self.config_data.get("daw_referencia") or ""))
        tk.Entry(
            win,
            textvariable=var_daw,
            bg="#101318",
            fg=COLOR_TEXTO,
            insertbackground=COLOR_TEXTO,
            relief=tk.FLAT,
        ).pack(fill=tk.X, padx=18, pady=(4, 8), ipady=4)

        frame_ia = tk.Frame(win, bg=COLOR_PANEL)
        frame_ia.pack(fill=tk.X, padx=18, pady=(2, 8))

        tk.Label(
            frame_ia,
            text="Proveedor IA:",
            bg=COLOR_PANEL,
            fg=COLOR_MUTED,
            font=("Segoe UI", 8, "bold"),
        ).grid(row=0, column=0, sticky=tk.W)

        tk.Label(
            frame_ia,
            text="API Key:",
            bg=COLOR_PANEL,
            fg=COLOR_MUTED,
            font=("Segoe UI", 8, "bold"),
        ).grid(row=0, column=1, sticky=tk.W)

        tk.Label(
            frame_ia,
            text="Modelo:",
            bg=COLOR_PANEL,
            fg=COLOR_MUTED,
            font=("Segoe UI", 8, "bold"),
        ).grid(row=0, column=2, sticky=tk.W)

        prov_inicial = str(self.config_data.get("proveedor_ia") or "Groq")
        if prov_inicial not in PROVEEDORES_IA:
            prov_inicial = "Groq"
        var_prov = tk.StringVar(value=prov_inicial)

        var_key = tk.StringVar(value=str(self.config_data.get("api_key_ia") or ""))
        var_mod = tk.StringVar(
            value=str(self.config_data.get("modelo_ia") or modelo_defecto_por_proveedor(prov_inicial))
        )

        combo_prov = ttk.Combobox(
            frame_ia,
            textvariable=var_prov,
            values=PROVEEDORES_IA,
            state="readonly",
            width=12,
        )
        combo_prov.grid(row=1, column=0, sticky=tk.EW, padx=(0, 8), ipady=2)

        def _al_cambiar_proveedor(_event=None):
            prov_sel = var_prov.get()
            var_key.set("")
            var_mod.set(modelo_defecto_por_proveedor(prov_sel))
            lbl_test_estado.config(text="", fg=COLOR_MUTED)

        combo_prov.bind("<<ComboboxSelected>>", _al_cambiar_proveedor)

        tk.Entry(
            frame_ia,
            textvariable=var_key,
            show="*",
            bg="#101318",
            fg=COLOR_TEXTO,
            insertbackground=COLOR_TEXTO,
            relief=tk.FLAT,
            width=24,
        ).grid(row=1, column=1, sticky=tk.EW, padx=(0, 8), ipady=3)

        tk.Entry(
            frame_ia,
            textvariable=var_mod,
            bg="#101318",
            fg=COLOR_TEXTO,
            insertbackground=COLOR_TEXTO,
            relief=tk.FLAT,
            width=22,
        ).grid(row=1, column=2, sticky=tk.EW, padx=(0, 8), ipady=3)

        lbl_test_estado = tk.Label(
            frame_ia,
            text="",
            bg=COLOR_PANEL,
            fg=COLOR_MUTED,
            font=("Segoe UI", 8, "bold"),
        )
        lbl_test_estado.grid(row=2, column=0, columnspan=4, sticky=tk.W, pady=(4, 0))

        def ejecutar_test_api():
            prov_actual = var_prov.get().strip() or "Groq"
            clave_actual = var_key.get().strip()
            modelo_actual = var_mod.get().strip() or modelo_defecto_por_proveedor(prov_actual)
            lbl_test_estado.config(text=f"Probando conexión con {prov_actual}...", fg=COLOR_MUTED)
            btn_test.config(state=tk.DISABLED)

            def tarea_test():
                ok, mensaje = probar_conexion_ia(prov_actual, clave_actual, modelo_actual)

                def actualizar_ui():
                    btn_test.config(state=tk.NORMAL)
                    lbl_test_estado.config(text=mensaje, fg=COLOR_EXITO if ok else COLOR_ERROR)

                win.after(0, actualizar_ui)

            threading.Thread(target=tarea_test, daemon=True).start()

        btn_test = tk.Button(
            frame_ia,
            text="TEST API",
            bg="#1E2430",
            fg=COLOR_DESCRIPCION,
            relief=tk.FLAT,
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=4,
            command=ejecutar_test_api,
        )
        btn_test.grid(row=1, column=3, sticky=tk.E)
        frame_ia.columnconfigure(1, weight=1)
        frame_ia.columnconfigure(2, weight=1)

        var_scan_init = tk.BooleanVar(value=bool(self.config_data.get("escanear_al_iniciar", False)))
        tk.Checkbutton(
            win,
            text="Escanear carpetas al iniciar",
            variable=var_scan_init,
            bg=COLOR_PANEL,
            fg=COLOR_TEXTO,
            selectcolor="#101318",
            activebackground=COLOR_PANEL,
            activeforeground=COLOR_TEXTO,
            font=("Segoe UI", 9),
        ).pack(anchor=tk.W, padx=18, pady=(2, 8))

        footer = tk.Frame(win, bg=COLOR_PANEL)
        footer.pack(fill=tk.X, padx=18, pady=(4, 14))

        tk.Button(
            footer,
            text="LIMPIAR HUÉRFANAS",
            bg="#1E2430",
            fg=COLOR_DESCRIPCION,
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
            padx=12,
            pady=6,
            command=lambda: self._limpiar_miniaturas_huerfanas(
                var_mini_dir.get().strip() or self.miniaturas_dir, lbl_test_estado
            ),
        ).pack(side=tk.LEFT)

        def guardar_todo():
            rutas_nuevas = [str(listbox_rutas.get(i)).strip() for i in range(listbox_rutas.size())]
            rutas_nuevas = [r for r in rutas_nuevas if r]
            if not rutas_nuevas:
                rutas_nuevas = list(RUTAS_VST_DEFECTO)

            prov_final = var_prov.get().strip() if var_prov.get().strip() in PROVEEDORES_IA else "Groq"
            mod_final = var_mod.get().strip() or modelo_defecto_por_proveedor(prov_final)

            self.config_data["rutas_escaneo"] = rutas_nuevas
            self.config_data["carpeta_miniaturas"] = var_mini_dir.get().strip() or os.path.join(
                self.datos_dir, "miniaturas"
            )
            self.config_data["daw_referencia"] = var_daw.get().strip()
            self.config_data["escanear_al_iniciar"] = bool(var_scan_init.get())
            self.config_data["proveedor_ia"] = prov_final
            self.config_data["api_key_ia"] = var_key.get().strip()
            self.config_data["modelo_ia"] = mod_final

            self._aplicar_carpeta_miniaturas()
            self._refrescar_daw_ui()
            self._guardar_configuracion()
            self._guardar_catalogo()
            self.var_estado.set("Configuración del portable guardada.")
            win.destroy()

        tk.Button(
            footer,
            text="GUARDAR",
            bg=COLOR_ACENTO,
            fg="#111111",
            activebackground="#FB923C",
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
            padx=16,
            pady=6,
            command=guardar_todo,
        ).pack(side=tk.RIGHT)


def main():
    limpiar_variables_proxy()
    root = tk.Tk()
    app = RhamScanVstApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
