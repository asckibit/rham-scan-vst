import ctypes
import hashlib
import json
import os
import platform
import re
import socket
import sys
import threading
import tkinter as tk
from datetime import datetime, timezone
from io import BytesIO
from tkinter import filedialog, messagebox, ttk
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

try:
    from PIL import Image, ImageDraw, ImageFont, ImageTk
    PIL_DISPONIBLE = True
except ImportError:
    Image = None
    ImageDraw = None
    ImageFont = None
    ImageTk = None
    PIL_DISPONIBLE = False


CATEGORIAS = ["SYNTH", "DYN", "EQ", "SAT", "SPACE", "MOD", "UTIL", "OTRO"]

PALETA_CATEGORIAS = {
    "SYNTH": "#FF7A2F",
    "DYN": "#F59E0B",
    "EQ": "#38BDF8",
    "SAT": "#EF4444",
    "SPACE": "#A855F7",
    "MOD": "#10B981",
    "UTIL": "#94A3B8",
    "OTRO": "#64748B",
}

FABRICANTES_CONOCIDOS = {
    "fabfilter": "FabFilter",
    "valhalla": "Valhalla DSP",
    "xfer": "Xfer Records",
    "u-he": "u-he",
    "uhe": "u-he",
    "waves": "Waves",
    "soundtoys": "Soundtoys",
    "native instruments": "Native Instruments",
    "arturia": "Arturia",
    "izotope": "iZotope",
    "slate digital": "Slate Digital",
    "neural dsp": "Neural DSP",
    "eventide": "Eventide",
    "softube": "Softube",
    "plugin alliance": "Plugin Alliance",
    "brainworx": "Brainworx",
    "kilohearts": "Kilohearts",
    "cableguys": "Cableguys",
    "tal": "TAL Software",
    "vital": "Vital Audio",
    "serum": "Xfer Records",
    "diva": "u-he",
    "zebra": "u-he",
    "hive": "u-he",
    "pro-q": "FabFilter",
    "pro-r": "FabFilter",
    "pro-c": "FabFilter",
    "pro-l": "FabFilter",
    "pro-ds": "FabFilter",
    "saturn": "FabFilter",
    "timeless": "FabFilter",
    "volcano": "FabFilter",
    "vintageverb": "Valhalla DSP",
    "valhallaroom": "Valhalla DSP",
    "valhalladelay": "Valhalla DSP",
    "supermassive": "Valhalla DSP",
    "decapitator": "Soundtoys",
    "echoboy": "Soundtoys",
    "crystallizer": "Soundtoys",
    "little altarboy": "Soundtoys",
    "cymatics": "Cymatics",
    "output": "Output",
    "spectrasonics": "Spectrasonics",
    "omnisphere": "Spectrasonics",
    "keyscape": "Spectrasonics",
    "trilian": "Spectrasonics",
    "antares": "Antares",
    "celemony": "Celemony",
    "melodyne": "Celemony",
    "tokyo dawn": "Tokyo Dawn Labs",
    "tdr": "Tokyo Dawn Labs",
    "air music": "AIR Music Tech",
    "ik multimedia": "IK Multimedia",
    "amplitube": "IK Multimedia",
    "t-racks": "IK Multimedia",
    "spitfire": "Spitfire Audio",
    "labs": "Spitfire Audio",
    "overloud": "Overloud",
    "korg": "KORG",
    "roland": "Roland",
    "steinberg": "Steinberg",
    "spectralayers": "Steinberg",
    "accentize": "Accentize",
    "baby audio": "Baby Audio",
    "black rooster": "Black Rooster Audio",
    "boz digital": "Boz Digital Labs",
    "cherry audio": "Cherry Audio",
    "d16": "D16 Group",
    "denise": "Denise Audio",
    "digital brain": "Digital Brain Instruments",
    "fender": "Fender",
    "goodhertz": "Goodhertz",
    "hornet": "HoRNet",
    "kush": "Kush Audio",
    "lexicon": "Lexicon",
    "liquidsonics": "LiquidSonics",
    "mcdsp": "McDSP",
    "mc dsp": "McDSP",
    "meldaproduction": "MeldaProduction",
    "melda": "MeldaProduction",
    "minimal audio": "Minimal Audio",
    "modartt": "Modartt",
    "pianoteq": "Modartt",
    "oeksound": "oeksound",
    "soothe": "oeksound",
    "spiff": "oeksound",
    "origin effects": "Origin Effects",
    "pitch innovations": "Pitch Innovations",
    "polychrome": "Polychrome DSP",
    "pspaudioware": "PSP Audioware",
    "purafied": "Purafied Audio",
    "refx": "reFX",
    "nexus": "reFX",
    "relab": "Relab Development",
    "rob papen": "Rob Papen",
    "sample logic": "Sample Logic",
    "sinuslabs": "Sinuslabs",
    "sonic charge": "Sonic Charge",
    "sonivox": "SONiVOX",
    "soundiron": "Soundiron",
    "steven slate": "Steven Slate Audio",
    "sugar bytes": "Sugar Bytes",
    "synchro arts": "Synchro Arts",
    "tracktion": "Tracktion",
    "united plugins": "United Plugins",
    "unfiltered audio": "Unfiltered Audio",
    "wavesfactory": "Wavesfactory",
    "waproduction": "W.A. Production",
    "xlnt": "XLNT",
    "yuroun": "Yuroun",
    "zplane": "zplane",
}

REGLAS_CATEGORIA = [
    ("SYNTH", [
        r"\bsynth\b", r"\bpoly\b", r"\banalog\b", r"\b303\b", r"\b808\b", r"\b909\b",
        r"\bbass\b", r"\blead\b", r"\bpad\b", r"\bpluck\b", r"\bwavetable\b", r"\bfm\b",
        r"\bserum\b", r"\bvital\b", r"\bdiva\b", r"\bhive\b", r"\bzebra\b", r"\bomnisphere\b",
        r"\bpigments\b", r"\bmonobass\b", r"\bsampler\b", r"\bkeys\b", r"\bpiano\b",
        r"\borgan\b", r"\bdrum\b", r"\bbeat\b", r"\bsine player\b",
    ]),
    ("DYN", [
        r"\bcomp\b", r"\bcompressor\b", r"\blimiter\b", r"\bgate\b", r"\bexpand\b",
        r"\btransient\b", r"\bshaper\b", r"\bclip\b", r"\bclipper\b", r"\bmaximizer\b",
        r"\bpro-c\b", r"\bpro-l\b", r"\bpro-ds\b", r"\bssl\b", r"\b1176\b", r"\bla-?2a\b",
        r"\bbus\b", r"\bdynamic\b", r"\blevel\b", r"\bduck\b",
    ]),
    ("EQ", [
        r"\beq\b", r"\bequalizer\b", r"\bfilter\b", r"\bnotch\b", r"\bshelf\b",
        r"\bband\b", r"\bpro-q\b", r"\bvolcano\b", r"\bpolyfreq\b", r"\bdynamic eq\b",
        r"\btilt\b", r"\bresonance\b",
    ]),
    ("SAT", [
        r"\bsat\b", r"\bsaturat\b", r"\bdistort\b", r"\bdistorsion\b", r"\bdrive\b",
        r"\boverdrive\b", r"\bfuzz\b", r"\bcrunch\b", r"\btape\b", r"\btube\b",
        r"\bbitcrush\b", r"\bcrush\b", r"\bdecapitator\b", r"\bsaturn\b", r"\bwarm\b",
        r"\bheat\b",
    ]),
    ("SPACE", [
        r"\breverb\b", r"\bdelay\b", r"\becho\b", r"\bspace\b", r"\broom\b", r"\bhall\b",
        r"\bplate\b", r"\bspring\b", r"\bshimmer\b", r"\bvalhalla\b", r"\bpro-r\b",
        r"\btimeless\b", r"\bechoboy\b", r"\bcrystallizer\b", r"\bambience\b",
    ]),
    ("MOD", [
        r"\bchorus\b", r"\bflanger\b", r"\bphaser\b", r"\bphase\b", r"\btremolo\b",
        r"\bvibrato\b", r"\brotary\b", r"\bensemble\b", r"\bmod\b", r"\bmodulation\b",
        r"\bwobble\b", r"\bpan\b", r"\bautopan\b", r"\bstereo\b", r"\bwidener\b",
        r"\bvocoder\b", r"\bformant\b",
    ]),
    ("UTIL", [
        r"\butil\b", r"\butility\b", r"\btuner\b", r"\bmeter\b", r"\banalyzer\b",
        r"\bgain\b", r"\btrim\b", r"\bmono\b", r"\bphase align\b", r"\bspectrum\b",
        r"\bscope\b", r"\bcheck\b", r"\bmanager\b",
    ]),
]


def habilitar_dpi_windows() -> None:
    if platform.system().lower() == "windows":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


def obtener_directorio_base() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def detectar_fabricante(nombre: str, ruta: str) -> str:
    texto_completo = f"{nombre} {ruta}".lower().replace("_", " ").replace("-", " ")
    partes_ruta = [p.strip() for p in re.split(r"[\\/]+", ruta) if p.strip()]
    carpetas_ignorar = {
        "c:", "d:", "e:", "program files", "program files (x86)", "common files",
        "vst3", "vstplugins", "steinberg", "audio", "plugins", "64bit", "32bit",
        "x64", "x86", "win64", "win32", "resources", "contents", "macos",
    }

    for clave, fabricante in FABRICANTES_CONOCIDOS.items():
        if re.search(r"(?<![a-z0-9])" + re.escape(clave) + r"(?![a-z0-9])", texto_completo):
            return fabricante

    for parte in partes_ruta[:-1]:
        limpia = parte.lower().strip()
        if limpia in carpetas_ignorar or re.match(r"^[a-z]:$", limpia):
            continue
        if len(parte) >= 3 and not parte.lower().startswith(nombre.lower()[:6]):
            return parte

    return "Desconocido"


def detectar_categoria(nombre: str, fabricante: str, ruta: str) -> str:
    texto = f"{nombre} {fabricante} {ruta}".lower().replace("_", " ")
    for categoria, patrones in REGLAS_CATEGORIA:
        for patron in patrones:
            if re.search(patron, texto):
                return categoria
    return "OTRO"


def tiene_conexion_red(timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection(("1.1.1.1", 53), timeout=timeout):
            return True
    except OSError:
        try:
            with socket.create_connection(("8.8.8.8", 53), timeout=timeout):
                return True
        except OSError:
            return False


def limpiar_nombre_archivo(texto: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9_-]+", "_", texto.strip()).strip("_")
    return base[:48] or "plugin"


def obtener_ruta_miniatura(plugin: dict, dir_miniaturas: str) -> str:
    clave = f"{plugin.get('nombre', '')}|{plugin.get('formato', '')}|{plugin.get('ruta', '')}"
    digest = hashlib.md5(clave.encode("utf-8", errors="ignore")).hexdigest()[:10]
    nombre_limpio = limpiar_nombre_archivo(plugin.get("nombre", "plugin"))
    return os.path.join(dir_miniaturas, f"{nombre_limpio}_{digest}.png")


def crear_miniatura_local_respaldo(plugin: dict, destino_png: str) -> bool:
    if not PIL_DISPONIBLE or Image is None or ImageDraw is None:
        return False
    try:
        os.makedirs(os.path.dirname(destino_png), exist_ok=True)
        ancho, alto = 320, 180
        cat = plugin.get("categoria", "OTRO")
        acento = PALETA_CATEGORIAS.get(cat, "#FF7A2F")
        nombre = (plugin.get("nombre") or "PLUGIN VST")[:28]
        fabricante = (plugin.get("fabricante") or "Desconocido")[:26]
        formato = f"{plugin.get('formato', 'VST')} · {plugin.get('arquitectura', '64-bit')}"

        img = Image.new("RGB", (ancho, alto), "#14171C")
        draw = ImageDraw.Draw(img)

        draw.rectangle([0, 0, ancho - 1, alto - 1], outline="#2A303B", width=2)
        draw.rectangle([0, 0, ancho, 6], fill=acento)
        draw.rectangle([16, 18, 96, 42], fill="#222730", outline=acento, width=1)

        fuente = ImageFont.load_default()
        draw.text((26, 24), cat, fill=acento, font=fuente)
        draw.text((16, 62), nombre, fill="#F3F5F8", font=fuente)
        draw.text((16, 92), f"Fab: {fabricante}", fill="#A8B2C2", font=fuente)
        draw.text((16, 116), formato, fill="#6EE7F9", font=fuente)
        draw.text((16, 150), "RHAM SCAN VST v1.2 · LOCAL", fill="#717B8C", font=fuente)

        img.save(destino_png, format="PNG")
        return os.path.isfile(destino_png) and os.path.getsize(destino_png) > 0
    except Exception:
        return False


def descargar_y_validar_imagen_url(url: str, destino_png: str, timeout: float = 4.0) -> bool:
    if not url or not url.startswith(("http://", "https://")):
        return False
    try:
        req = Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                ),
                "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
            },
        )
        with urlopen(req, timeout=timeout) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "image" not in ctype and not url.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                return False
            data = resp.read(2_500_000)
            if not data or len(data) < 256:
                return False

        os.makedirs(os.path.dirname(destino_png), exist_ok=True)
        if PIL_DISPONIBLE and Image is not None:
            with Image.open(BytesIO(data)) as im:
                if im.width < 48 or im.height < 32:
                    return False
                convertida = im.convert("RGB")
                convertida.thumbnail((480, 320))
                convertida.save(destino_png, format="PNG")
            return os.path.isfile(destino_png) and os.path.getsize(destino_png) > 0

        with open(destino_png, "wb") as f:
            f.write(data)
        return os.path.isfile(destino_png) and os.path.getsize(destino_png) > 0
    except Exception:
        return False


def buscar_urls_imagen_duckduckgo(consulta: str, timeout: float = 4.0) -> list[str]:
    urls_encontradas: list[str] = []
    try:
        q = quote_plus(consulta)
        url = f"https://html.duckduckgo.com/html/?q={q}"
        req = Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "en-US,en;q=0.9,es;q=0.8",
            },
        )
        with urlopen(req, timeout=timeout) as resp:
            html = resp.read(400_000).decode("utf-8", errors="ignore")

        for match in re.findall(r"https?://[^\s\"'<>\\)]+\.(?:png|jpg|jpeg|webp)", html, flags=re.IGNORECASE):
            limpia = match.replace("&amp;", "&")
            if "duckduckgo.com" not in limpia.lower() and limpia not in urls_encontradas:
                urls_encontradas.append(limpia)
                if len(urls_encontradas) >= 3:
                    break
    except Exception:
        pass
    return urls_encontradas


def obtener_miniatura_plugin(plugin: dict, dir_miniaturas: str, permitir_red: bool) -> tuple[str, bool]:
    destino = obtener_ruta_miniatura(plugin, dir_miniaturas)
    if os.path.isfile(destino) and os.path.getsize(destino) > 0:
        return destino, True

    if permitir_red:
        nombre = plugin.get("nombre", "").strip()
        fabricante = plugin.get("fabricante", "").strip()
        consultas = []
        if fabricante and fabricante.lower() != "desconocido":
            consultas.append(f"{nombre} {fabricante} vst plugin")
        consultas.append(f"{nombre} vst plugin gui")

        for consulta in consultas:
            for url_img in buscar_urls_imagen_duckduckgo(consulta):
                if descargar_y_validar_imagen_url(url_img, destino):
                    return destino, True

    if crear_miniatura_local_respaldo(plugin, destino):
        return destino, True

    return "", False


def detectar_arquitectura_pe(ruta_archivo: str) -> str:
    try:
        with open(ruta_archivo, "rb") as f:
            mz = f.read(2)
            if mz != b"MZ":
                return "64-bit"
            f.seek(0x3C)
            pe_offset_bytes = f.read(4)
            if len(pe_offset_bytes) < 4:
                return "64-bit"
            pe_offset = int.from_bytes(pe_offset_bytes, "little")
            f.seek(pe_offset)
            sig = f.read(4)
            if sig != b"PE\x00\x00":
                return "64-bit"
            machine_bytes = f.read(2)
            if len(machine_bytes) < 2:
                return "64-bit"
            machine = int.from_bytes(machine_bytes, "little")
            if machine == 0x8664:
                return "64-bit"
            if machine == 0x014C:
                return "32-bit"
    except Exception:
        pass
    return "64-bit"


def escanear_rutas_vst(rutas: list[str]) -> list[dict]:
    encontrados: list[dict] = []
    vistos: set[str] = set()

    for ruta_raiz in rutas:
        if not ruta_raiz or not os.path.isdir(ruta_raiz):
            continue
        for raiz, dirs, archivos in os.walk(ruta_raiz):
            for nombre_dir in list(dirs):
                if nombre_dir.lower().endswith(".vst3"):
                    ruta_completa = os.path.join(raiz, nombre_dir)
                    clave = os.path.normcase(os.path.abspath(ruta_completa))
                    if clave in vistos:
                        continue
                    vistos.add(clave)
                    nombre_plugin = nombre_dir[:-5]
                    fabricante = detectar_fabricante(nombre_plugin, ruta_completa)
                    categoria = detectar_categoria(nombre_plugin, fabricante, ruta_completa)
                    encontrados.append({
                        "nombre": nombre_plugin,
                        "fabricante": fabricante,
                        "categoria": categoria,
                        "formato": "VST3",
                        "arquitectura": "64-bit",
                        "ruta": ruta_completa,
                        "favorito": False,
                        "miniatura": "",
                    })
                    dirs.remove(nombre_dir)

            for archivo in archivos:
                if archivo.lower().endswith(".dll"):
                    ruta_completa = os.path.join(raiz, archivo)
                    clave = os.path.normcase(os.path.abspath(ruta_completa))
                    if clave in vistos:
                        continue
                    vistos.add(clave)
                    nombre_plugin = archivo[:-4]
                    fabricante = detectar_fabricante(nombre_plugin, ruta_completa)
                    categoria = detectar_categoria(nombre_plugin, fabricante, ruta_completa)
                    arq = detectar_arquitectura_pe(ruta_completa)
                    encontrados.append({
                        "nombre": nombre_plugin,
                        "fabricante": fabricante,
                        "categoria": categoria,
                        "formato": "VST2",
                        "arquitectura": arq,
                        "ruta": ruta_completa,
                        "favorito": False,
                        "miniatura": "",
                    })

    return encontrados


class RhamScanVstApp:
    COL_ORDENABLES = ("nombre", "fabricante", "categoria")

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("RHAM SCAN VST v1.2")
        self.root.geometry("1240x750")
        self.root.minsize(980, 620)
        self.root.configure(bg="#111317")

        self.base_dir = obtener_directorio_base()
        self.datos_dir = os.path.join(self.base_dir, "datos")
        self.miniaturas_dir = os.path.join(self.datos_dir, "miniaturas")
        self.catalogo_path = os.path.join(self.datos_dir, "catalogo.json")
        os.makedirs(self.miniaturas_dir, exist_ok=True)

        self.plugins: list[dict] = []
        self.plugins_filtrados: list[dict] = []
        self.rutas_vst: list[str] = [
            r"C:\Program Files\Common Files\VST3",
            r"C:\Program Files\VstPlugins",
            r"C:\Program Files\Steinberg\VstPlugins",
        ]
        self.daw_referencia = ""
        self.escanear_al_iniciar = False
        self.sincronizar_al_iniciar = False

        self.modo_cache = "AUTO-CACHE"
        self.bypass_red = False
        self.online = False
        self.ocupado = False
        self._foto_preview = None

        self.columna_orden = "fabricante"
        self.orden_descendente = False

        self.var_busqueda = tk.StringVar()
        self.var_categoria = tk.StringVar(value="TODO")
        self.var_formato = tk.StringVar(value="TODO")
        self.var_arquitectura = tk.StringVar(value="TODO")
        self.var_fabricante = tk.StringVar(value="TODO")
        self.var_solo_favoritos = tk.BooleanVar(value=False)
        self.var_ruta_actual = tk.StringVar(value=self.rutas_vst[0])

        self._configurar_estilos()
        self._construir_interfaz()
        self._enlazar_eventos()
        self._cargar_catalogo_inicial()
        self._verificar_red_en_segundo_plano()

        if self.escanear_al_iniciar:
            self.root.after(250, self._iniciar_escaneo)
        elif self.sincronizar_al_iniciar and self.plugins:
            self.root.after(450, self._sincronizar_cache_click)

    def _configurar_estilos(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(
            "Rham.Treeview",
            background="#16191F",
            foreground="#E6EAF0",
            fieldbackground="#16191F",
            bordercolor="#262B35",
            rowheight=28,
            font=("Segoe UI", 9),
        )
        style.map(
            "Rham.Treeview",
            background=[("selected", "#3B1E10")],
            foreground=[("selected", "#FFB37A")],
        )
        style.configure(
            "Rham.Treeview.Heading",
            background="#20252E",
            foreground="#F4F6F9",
            bordercolor="#2D3442",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padding=(6, 6),
        )
        style.map(
            "Rham.Treeview.Heading",
            background=[("active", "#2C3340")],
            foreground=[("active", "#5CE1E6")],
        )
        style.configure(
            "Rham.TCombobox",
            fieldbackground="#1B1F27",
            background="#252A34",
            foreground="#F0F3F8",
            arrowcolor="#FF7A2F",
            bordercolor="#2E3542",
        )
        style.map(
            "Rham.TCombobox",
            fieldbackground=[("readonly", "#1B1F27")],
            foreground=[("readonly", "#F0F3F8")],
        )

    def _construir_interfaz(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        # Barra superior cobre metálico
        top_outer = tk.Frame(self.root, bg="#C85A17", padx=2, pady=2)
        top_outer.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        top_outer.columnconfigure(1, weight=1)

        top_bar = tk.Frame(top_outer, bg="#171A20", padx=10, pady=8)
        top_bar.grid(row=0, column=0, sticky="ew")
        top_bar.columnconfigure(1, weight=1)

        brand_box = tk.Frame(top_bar, bg="#2A160B", highlightbackground="#E06D22", highlightthickness=1, padx=10, pady=5)
        brand_box.grid(row=0, column=0, padx=(0, 10))
        tk.Label(
            brand_box,
            text="RHAM  SCAN  VST  v1.2",
            bg="#2A160B",
            fg="#FF9E5E",
            font=("Segoe UI", 11, "bold"),
        ).pack()

        search_frame = tk.Frame(top_bar, bg="#101318", highlightbackground="#2D3442", highlightthickness=1)
        search_frame.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        search_frame.columnconfigure(1, weight=1)

        tk.Label(search_frame, text="🔍", bg="#101318", fg="#FF8A3D", font=("Segoe UI", 10)).grid(
            row=0, column=0, padx=(8, 4), pady=5
        )
        self.entrada_busqueda = tk.Entry(
            search_frame,
            textvariable=self.var_busqueda,
            bg="#101318",
            fg="#F2F5F9",
            insertbackground="#5CE1E6",
            relief="flat",
            font=("Segoe UI", 10),
        )
        self.entrada_busqueda.grid(row=0, column=1, sticky="ew", padx=(0, 8), pady=5)

        self.lbl_shortcut = tk.Label(
            search_frame,
            text="Ctrl K",
            bg="#1E232C",
            fg="#9AA5B8",
            font=("Segoe UI", 8, "bold"),
            padx=6,
            pady=2,
        )
        self.lbl_shortcut.grid(row=0, column=2, padx=(0, 6))

        indicators_frame = tk.Frame(top_bar, bg="#171A20")
        indicators_frame.grid(row=0, column=2)

        self.lbl_estado_red = tk.Label(
            indicators_frame,
            text="● VERIFICANDO",
            bg="#10252A",
            fg="#5CE1E6",
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=7,
        )
        self.lbl_estado_red.pack(side="left", padx=(0, 6))

        self.lbl_contador_cache = tk.Label(
            indicators_frame,
            text="0 / 0 CACHÉ",
            bg="#2A1E0A",
            fg="#FBBF24",
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=7,
        )
        self.lbl_contador_cache.pack(side="left", padx=(0, 6))

        self.btn_config = tk.Button(
            indicators_frame,
            text="⚙ CONFIG",
            bg="#262B35",
            fg="#F3F5F8",
            activebackground="#343B48",
            activeforeground="#FFFFFF",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=6,
            cursor="hand2",
            command=self._abrir_config_portable,
        )
        self.btn_config.pack(side="left", padx=(0, 6))

        self.btn_exportar = tk.Button(
            indicators_frame,
            text="EXPORTAR .TXT",
            bg="#9A3F0C",
            fg="#FFF7F2",
            activebackground="#B84D10",
            activeforeground="#FFFFFF",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=12,
            pady=6,
            cursor="hand2",
            command=self._exportar_txt,
        )
        self.btn_exportar.pack(side="left")

        # Cuerpo principal
        body = tk.Frame(self.root, bg="#111317")
        body.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        # Panel izquierdo
        left_panel = tk.Frame(body, bg="#15181E", highlightbackground="#262B35", highlightthickness=1, width=215, padx=10, pady=10)
        left_panel.grid(row=0, column=0, sticky="ns", padx=(0, 8))
        left_panel.grid_propagate(False)

        tk.Label(
            left_panel,
            text="CATEGORÍAS",
            bg="#15181E",
            fg="#FF8A3D",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 6))

        self.botones_categoria: dict[str, tk.Button] = {}
        for cat in ["TODO"] + CATEGORIAS:
            btn = tk.Button(
                left_panel,
                text=f"{cat} (0)",
                bg="#1C2028",
                fg="#D7DDE8",
                activebackground="#2B313D",
                activeforeground="#FFFFFF",
                relief="flat",
                anchor="w",
                font=("Segoe UI", 8, "bold"),
                padx=8,
                pady=5,
                cursor="hand2",
                command=lambda c=cat: self._seleccionar_categoria(c),
            )
            btn.pack(fill="x", pady=2)
            self.botones_categoria[cat] = btn

        tk.Label(left_panel, text="FORMATO", bg="#15181E", fg="#9AA5B8", font=("Segoe UI", 8, "bold"), anchor="w").pack(
            fill="x", pady=(10, 2)
        )
        cb_formato = ttk.Combobox(
            left_panel,
            textvariable=self.var_formato,
            values=["TODO", "VST3", "VST2"],
            state="readonly",
            style="Rham.TCombobox",
        )
        cb_formato.pack(fill="x")
        cb_formato.bind("<<ComboboxSelected>>", lambda _e: self._aplicar_filtros())

        tk.Label(left_panel, text="ARQUITECTURA", bg="#15181E", fg="#9AA5B8", font=("Segoe UI", 8, "bold"), anchor="w").pack(
            fill="x", pady=(8, 2)
        )
        cb_arq = ttk.Combobox(
            left_panel,
            textvariable=self.var_arquitectura,
            values=["TODO", "64-bit", "32-bit"],
            state="readonly",
            style="Rham.TCombobox",
        )
        cb_arq.pack(fill="x")
        cb_arq.bind("<<ComboboxSelected>>", lambda _e: self._aplicar_filtros())

        tk.Label(left_panel, text="FABRICANTE", bg="#15181E", fg="#9AA5B8", font=("Segoe UI", 8, "bold"), anchor="w").pack(
            fill="x", pady=(8, 2)
        )
        self.cb_fabricante = ttk.Combobox(
            left_panel,
            textvariable=self.var_fabricante,
            values=["TODO"],
            state="readonly",
            style="Rham.TCombobox",
        )
        self.cb_fabricante.pack(fill="x")
        self.cb_fabricante.bind("<<ComboboxSelected>>", lambda _e: self._aplicar_filtros())

        chk_fav = tk.Checkbutton(
            left_panel,
            text="★ SOLO FAVORITOS",
            variable=self.var_solo_favoritos,
            bg="#15181E",
            fg="#FBBF24",
            selectcolor="#1C2028",
            activebackground="#15181E",
            activeforeground="#FBBF24",
            font=("Segoe UI", 8, "bold"),
            command=self._aplicar_filtros,
        )
        chk_fav.pack(anchor="w", pady=(10, 0))

        # Contenedor central + vista previa
        right_container = tk.Frame(body, bg="#111317")
        right_container.grid(row=0, column=1, sticky="nsew")
        right_container.columnconfigure(0, weight=3)
        right_container.columnconfigure(1, weight=1, minsize=250)
        right_container.rowconfigure(0, weight=1)

        center_panel = tk.Frame(right_container, bg="#15181E", highlightbackground="#262B35", highlightthickness=1, padx=10, pady=8)
        center_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        center_panel.columnconfigure(0, weight=1)
        center_panel.rowconfigure(1, weight=1)

        header_bar = tk.Frame(center_panel, bg="#15181E")
        header_bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        header_bar.columnconfigure(0, weight=1)

        self.lbl_resumen_catalogo = tk.Label(
            header_bar,
            text="CATÁLOGO · 0 MOSTRADOS / 0 DETECTADOS · 0 EN CACHÉ LOCAL",
            bg="#15181E",
            fg="#E6EAF0",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        )
        self.lbl_resumen_catalogo.grid(row=0, column=0, sticky="w")

        self.btn_sync_cache = tk.Button(
            header_bar,
            text="↻ SINCRONIZAR CACHÉ",
            bg="#1C2430",
            fg="#5CE1E6",
            activebackground="#273242",
            activeforeground="#8EF0F4",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=4,
            cursor="hand2",
            command=self._sincronizar_cache_click,
        )
        self.btn_sync_cache.grid(row=0, column=1, sticky="e")

        tree_frame = tk.Frame(center_panel, bg="#16191F")
        tree_frame.grid(row=1, column=0, sticky="nsew")
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)

        columnas = ("nombre", "fabricante", "categoria", "formato", "arquitectura", "miniatura", "fav")
        self.tree = ttk.Treeview(tree_frame, columns=columnas, show="headings", style="Rham.Treeview", selectmode="browse")

        anchos = {
            "nombre": 210,
            "fabricante": 135,
            "categoria": 95,
            "formato": 75,
            "arquitectura": 75,
            "miniatura": 150,
            "fav": 45,
        }
        alineaciones = {
            "nombre": "w",
            "fabricante": "w",
            "categoria": "center",
            "formato": "center",
            "arquitectura": "center",
            "miniatura": "w",
            "fav": "center",
        }
        for col in columnas:
            self.tree.column(col, width=anchos[col], minwidth=45, anchor=alineaciones[col])

        scroll_y = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        scroll_x = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")

        self.tree.tag_configure("par", background="#16191F")
        self.tree.tag_configure("impar", background="#1B1F27")

        # Inspector lateral
        inspector = tk.Frame(right_container, bg="#15181E", highlightbackground="#262B35", highlightthickness=1, padx=10, pady=10)
        inspector.grid(row=0, column=1, sticky="nsew")
        inspector.columnconfigure(0, weight=1)

        tk.Label(
            inspector,
            text="VISTA PREVIA DEL PLUGIN",
            bg="#15181E",
            fg="#FF8A3D",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", pady=(0, 8))

        preview_box = tk.Frame(inspector, bg="#0F1216", highlightbackground="#2E3542", highlightthickness=1, height=145)
        preview_box.grid(row=1, column=0, sticky="ew")
        preview_box.grid_propagate(False)
        preview_box.columnconfigure(0, weight=1)
        preview_box.rowconfigure(0, weight=1)

        self.lbl_preview_img = tk.Label(
            preview_box,
            text="Selecciona un plugin\npara ver su miniatura",
            bg="#0F1216",
            fg="#7E899B",
            font=("Segoe UI", 8),
        )
        self.lbl_preview_img.grid(row=0, column=0, sticky="nsew")

        self.lbl_det_nombre = tk.Label(
            inspector,
            text="—",
            bg="#15181E",
            fg="#F4F6F9",
            font=("Segoe UI", 10, "bold"),
            anchor="w",
            wraplength=220,
            justify="left",
        )
        self.lbl_det_nombre.grid(row=2, column=0, sticky="ew", pady=(10, 2))

        self.lbl_det_fabricante = tk.Label(
            inspector,
            text="Fabricante: —",
            bg="#15181E",
            fg="#A8B2C2",
            font=("Segoe UI", 8),
            anchor="w",
            wraplength=220,
            justify="left",
        )
        self.lbl_det_fabricante.grid(row=3, column=0, sticky="ew", pady=1)

        self.lbl_det_meta = tk.Label(
            inspector,
            text="Formato: — · Arq: —",
            bg="#15181E",
            fg="#5CE1E6",
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        )
        self.lbl_det_meta.grid(row=4, column=0, sticky="ew", pady=(2, 8))

        tk.Label(
            inspector,
            text="CATEGORÍA ASIGNADA",
            bg="#15181E",
            fg="#9AA5B8",
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        ).grid(row=5, column=0, sticky="ew", pady=(0, 2))

        self.var_det_categoria = tk.StringVar(value="OTRO")
        self.cb_det_categoria = ttk.Combobox(
            inspector,
            textvariable=self.var_det_categoria,
            values=CATEGORIAS,
            state="readonly",
            style="Rham.TCombobox",
        )
        self.cb_det_categoria.grid(row=6, column=0, sticky="ew")
        self.cb_det_categoria.bind("<<ComboboxSelected>>", self._cambiar_categoria_seleccionada)

        self.btn_det_fav = tk.Button(
            inspector,
            text="☆ MARCAR FAVORITO",
            bg="#1E232C",
            fg="#FBBF24",
            activebackground="#2A313E",
            activeforeground="#FDE68A",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            pady=6,
            cursor="hand2",
            command=self._alternar_favorito_seleccionado,
        )
        self.btn_det_fav.grid(row=7, column=0, sticky="ew", pady=(8, 0))

        self.lbl_det_ruta = tk.Label(
            inspector,
            text="",
            bg="#15181E",
            fg="#717B8C",
            font=("Segoe UI", 7),
            anchor="w",
            wraplength=220,
            justify="left",
        )
        self.lbl_det_ruta.grid(row=8, column=0, sticky="ew", pady=(10, 0))

        # Barra inferior
        bottom_outer = tk.Frame(self.root, bg="#262B35", padx=1, pady=1)
        bottom_outer.grid(row=2, column=0, sticky="ew", padx=8, pady=(4, 8))
        bottom_outer.columnconfigure(0, weight=1)

        bottom_bar = tk.Frame(bottom_outer, bg="#15181E", padx=8, pady=6)
        bottom_bar.grid(row=0, column=0, sticky="ew")
        bottom_bar.columnconfigure(1, weight=1)

        tk.Label(
            bottom_bar,
            text="RUTA VST:",
            bg="#15181E",
            fg="#FF8A3D",
            font=("Segoe UI", 8, "bold"),
        ).grid(row=0, column=0, padx=(0, 6))

        tk.Entry(
            bottom_bar,
            textvariable=self.var_ruta_actual,
            state="readonly",
            readonlybackground="#101318",
            fg="#CBD5E1",
            relief="flat",
            font=("Segoe UI", 8),
        ).grid(row=0, column=1, sticky="ew", padx=(0, 6), ipady=4)

        controls_box = tk.Frame(bottom_bar, bg="#15181E")
        controls_box.grid(row=0, column=2)

        tk.Button(
            controls_box,
            text="EXAMINAR...",
            bg="#222731",
            fg="#E6EAF0",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=4,
            cursor="hand2",
            command=self._examinar_carpeta,
        ).pack(side="left", padx=(0, 4))

        self.btn_escanear = tk.Button(
            controls_box,
            text="ESCANEAR CARPETAS",
            bg="#B84A0E",
            fg="#FFFFFF",
            activebackground="#D45814",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=4,
            cursor="hand2",
            command=self._iniciar_escaneo,
        )
        self.btn_escanear.pack(side="left", padx=(0, 6))

        self.btn_auto_cache = tk.Button(
            controls_box,
            text="AUTO-CACHE",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=4,
            cursor="hand2",
            command=lambda: self._set_modo_cache("AUTO-CACHE"),
        )
        self.btn_auto_cache.pack(side="left", padx=(0, 4))

        self.btn_solo_local = tk.Button(
            controls_box,
            text="SOLO-LOCAL",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=4,
            cursor="hand2",
            command=lambda: self._set_modo_cache("SOLO-LOCAL"),
        )
        self.btn_solo_local.pack(side="left", padx=(0, 6))

        self.btn_fav_filtro = tk.Button(
            controls_box,
            text="★ FAV",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=4,
            cursor="hand2",
            command=self._alternar_filtro_fav_rapido,
        )
        self.btn_fav_filtro.pack(side="left", padx=(0, 8))

        self.btn_bypass = tk.Button(
            controls_box,
            text="BYPASS RED: OFF",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=4,
            cursor="hand2",
            command=self._alternar_bypass_red,
        )
        self.btn_bypass.pack(side="left")

        self._refrescar_botones_modo()
        self._actualizar_encabezados_columnas()

    def _enlazar_eventos(self) -> None:
        self.var_busqueda.trace_add("write", lambda *_args: self._aplicar_filtros())
        self.root.bind("<Control-k>", lambda _e: self._enfocar_busqueda())
        self.root.bind("<Control-K>", lambda _e: self._enfocar_busqueda())
        self.tree.bind("<<TreeviewSelect>>", self._on_seleccion_tabla)
        self.tree.bind("<Double-1>", self._on_doble_clic_tabla)
        self.root.protocol("WM_DELETE_WINDOW", self._al_cerrar)

    def _enfocar_busqueda(self) -> None:
        self.entrada_busqueda.focus_set()
        self.entrada_busqueda.select_range(0, tk.END)

    def _actualizar_encabezados_columnas(self) -> None:
        titulos_base = {
            "nombre": "PLUGIN VST",
            "fabricante": "FABRICANTE",
            "categoria": "CATEGORÍA",
            "formato": "FORMATO",
            "arquitectura": "ARQ",
            "miniatura": "MINIATURA",
            "fav": "FAV",
        }
        for col, base in titulos_base.items():
            if col in self.COL_ORDENABLES:
                if col == self.columna_orden:
                    flecha = " ▼" if self.orden_descendente else " ▲"
                    texto = f"{base}{flecha}"
                else:
                    texto = base
                self.tree.heading(col, text=texto, command=lambda c=col: self._ordenar_por_columna(c))
            else:
                self.tree.heading(col, text=base, command="")

    def _clave_orden_plugin(self, plugin: dict, columna: str, descendente: bool) -> tuple:
        nombre = (plugin.get("nombre") or "").lower()
        fabricante = (plugin.get("fabricante") or "Desconocido").strip()
        es_desconocido = 1 if (not fabricante or fabricante.lower() == "desconocido") else 0
        fab_lower = fabricante.lower()
        categoria = (plugin.get("categoria") or "OTRO").lower()

        if columna == "fabricante":
            if descendente:
                return (es_desconocido, [-ord(c) for c in fab_lower], nombre)
            return (es_desconocido, fab_lower, nombre)

        if columna == "categoria":
            if descendente:
                return ([-ord(c) for c in categoria], es_desconocido, fab_lower, nombre)
            return (categoria, es_desconocido, fab_lower, nombre)

        if descendente:
            return ([-ord(c) for c in nombre], es_desconocido, fab_lower)
        return (nombre, es_desconocido, fab_lower)

    def _ordenar_plugins(self, lista: list[dict]) -> list[dict]:
        return sorted(
            lista,
            key=lambda p: self._clave_orden_plugin(p, self.columna_orden, self.orden_descendente),
        )

    def _ordenar_por_columna(self, columna: str) -> None:
        if columna not in self.COL_ORDENABLES:
            return
        if self.columna_orden == columna:
            self.orden_descendente = not self.orden_descendente
        else:
            self.columna_orden = columna
            self.orden_descendente = False
        self._actualizar_encabezados_columnas()
        self._aplicar_filtros()

    def _refrescar_botones_modo(self) -> None:
        if self.modo_cache == "AUTO-CACHE":
            self.btn_auto_cache.configure(bg="#2E1A0B", fg="#FF9E5E")
            self.btn_solo_local.configure(bg="#222731", fg="#9AA5B8")
        else:
            self.btn_auto_cache.configure(bg="#222731", fg="#9AA5B8")
            self.btn_solo_local.configure(bg="#10292E", fg="#5CE1E6")

        if self.var_solo_favoritos.get():
            self.btn_fav_filtro.configure(bg="#332609", fg="#FBBF24")
        else:
            self.btn_fav_filtro.configure(bg="#222731", fg="#CBD5E1")

        if self.bypass_red:
            self.btn_bypass.configure(bg="#381418", fg="#F87171", text="BYPASS RED: ON")
        else:
            self.btn_bypass.configure(bg="#222731", fg="#A8B2C2", text="BYPASS RED: OFF")

    def _set_modo_cache(self, modo: str) -> None:
        self.modo_cache = modo
        self._refrescar_botones_modo()
        self._guardar_catalogo()

    def _alternar_filtro_fav_rapido(self) -> None:
        self.var_solo_favoritos.set(not self.var_solo_favoritos.get())
        self._refrescar_botones_modo()
        self._aplicar_filtros()

    def _alternar_bypass_red(self) -> None:
        self.bypass_red = not self.bypass_red
        self._refrescar_botones_modo()
        self._actualizar_etiqueta_red()
        self._guardar_catalogo()

    def _actualizar_etiqueta_red(self) -> None:
        if self.bypass_red:
            self.lbl_estado_red.configure(text="● BYPASS RED", bg="#381418", fg="#F87171")
        elif self.online:
            self.lbl_estado_red.configure(text="● ONLINE", bg="#0D291E", fg="#34D399")
        else:
            self.lbl_estado_red.configure(text="● OFFLINE", bg="#2A210B", fg="#FBBF24")

    def _verificar_red_en_segundo_plano(self) -> None:
        def tarea() -> None:
            estado = tiene_conexion_red()
            self.root.after(0, lambda: self._set_estado_red(estado))

        threading.Thread(target=tarea, daemon=True).start()

    def _set_estado_red(self, estado: bool) -> None:
        self.online = estado
        self._actualizar_etiqueta_red()

    def _cargar_catalogo_inicial(self) -> None:
        if os.path.isfile(self.catalogo_path):
            try:
                with open(self.catalogo_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.rutas_vst = data.get("rutas_vst") or self.rutas_vst
                ruta_mini_cfg = data.get("miniaturas_dir")
                if ruta_mini_cfg:
                    self.miniaturas_dir = os.path.normpath(ruta_mini_cfg)
                self.daw_referencia = data.get("daw_referencia", "")
                self.escanear_al_iniciar = bool(data.get("escanear_al_iniciar", False))
                self.sincronizar_al_iniciar = bool(data.get("sincronizar_al_iniciar", False))
                self.modo_cache = data.get("modo_cache", "AUTO-CACHE")
                self.bypass_red = bool(data.get("bypass_red", False))
                self.plugins = data.get("plugins") or []
            except Exception:
                self.plugins = []

        os.makedirs(self.miniaturas_dir, exist_ok=True)

        for p in self.plugins:
            if not p.get("fabricante") or p.get("fabricante") == "Desconocido":
                fab = detectar_fabricante(p.get("nombre", ""), p.get("ruta", ""))
                if fab != "Desconocido":
                    p["fabricante"] = fab
            if not p.get("categoria") or p.get("categoria") == "OTRO":
                cat = detectar_categoria(p.get("nombre", ""), p.get("fabricante", ""), p.get("ruta", ""))
                if cat != "OTRO":
                    p["categoria"] = cat

        self.columna_orden = "fabricante"
        self.orden_descendente = False
        self.plugins = self._ordenar_plugins(self.plugins)

        self.var_ruta_actual.set(self.rutas_vst[0] if self.rutas_vst else "")
        self._refrescar_botones_modo()
        self._actualizar_encabezados_columnas()
        self._actualizar_combo_fabricantes()
        self._aplicar_filtros()

    def _guardar_catalogo(self) -> None:
        try:
            os.makedirs(self.datos_dir, exist_ok=True)
            payload = {
                "actualizado_en": datetime.now(timezone.utc).isoformat(),
                "rutas_vst": self.rutas_vst,
                "miniaturas_dir": self.miniaturas_dir,
                "daw_referencia": self.daw_referencia,
                "escanear_al_iniciar": self.escanear_al_iniciar,
                "sincronizar_al_iniciar": self.sincronizar_al_iniciar,
                "modo_cache": self.modo_cache,
                "bypass_red": self.bypass_red,
                "plugins": self.plugins,
            }
            with open(self.catalogo_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _contar_en_cache(self) -> int:
        total = 0
        for p in self.plugins:
            ruta_mini = p.get("miniatura") or obtener_ruta_miniatura(p, self.miniaturas_dir)
            if ruta_mini and os.path.isfile(ruta_mini) and os.path.getsize(ruta_mini) > 0:
                total += 1
        return total

    def _actualizar_combo_fabricantes(self) -> None:
        fabs = sorted(
            {(p.get("fabricante") or "Desconocido") for p in self.plugins},
            key=lambda x: (x.lower() == "desconocido", x.lower()),
        )
        actual = self.var_fabricante.get()
        valores = ["TODO"] + fabs
        self.cb_fabricante.configure(values=valores)
        if actual not in valores:
            self.var_fabricante.set("TODO")

    def _seleccionar_categoria(self, categoria: str) -> None:
        self.var_categoria.set(categoria)
        self._aplicar_filtros()

    def _actualizar_botones_categoria(self, conteos: dict[str, int], total_general: int) -> None:
        activa = self.var_categoria.get()
        for cat, btn in self.botones_categoria.items():
            cantidad = total_general if cat == "TODO" else conteos.get(cat, 0)
            btn.configure(text=f"{cat} ({cantidad})")
            if cat == activa:
                btn.configure(bg="#9A3F0C", fg="#FFFFFF")
            else:
                btn.configure(bg="#1C2028", fg="#D7DDE8")

    def _aplicar_filtros(self) -> None:
        texto = self.var_busqueda.get().strip().lower()
        cat_filtro = self.var_categoria.get()
        fmt_filtro = self.var_formato.get()
        arq_filtro = self.var_arquitectura.get()
        fab_filtro = self.var_fabricante.get()
        solo_fav = self.var_solo_favoritos.get()

        conteos = {c: 0 for c in CATEGORIAS}
        total_sin_cat = 0
        for p in self.plugins:
            if fmt_filtro != "TODO" and p.get("formato") != fmt_filtro:
                continue
            if arq_filtro != "TODO" and p.get("arquitectura") != arq_filtro:
                continue
            if fab_filtro != "TODO" and (p.get("fabricante") or "Desconocido") != fab_filtro:
                continue
            if solo_fav and not p.get("favorito"):
                continue
            if texto:
                haystack = f"{p.get('nombre', '')} {p.get('fabricante', '')} {p.get('categoria', '')} {p.get('formato', '')}".lower()
                if texto not in haystack:
                    continue
            total_sin_cat += 1
            c_p = p.get("categoria", "OTRO")
            if c_p in conteos:
                conteos[c_p] += 1

        self._actualizar_botones_categoria(conteos, total_sin_cat)

        filtrados: list[dict] = []
        for p in self.plugins:
            if cat_filtro != "TODO" and p.get("categoria", "OTRO") != cat_filtro:
                continue
            if fmt_filtro != "TODO" and p.get("formato") != fmt_filtro:
                continue
            if arq_filtro != "TODO" and p.get("arquitectura") != arq_filtro:
                continue
            if fab_filtro != "TODO" and (p.get("fabricante") or "Desconocido") != fab_filtro:
                continue
            if solo_fav and not p.get("favorito"):
                continue
            if texto:
                haystack = f"{p.get('nombre', '')} {p.get('fabricante', '')} {p.get('categoria', '')} {p.get('formato', '')}".lower()
                if texto not in haystack:
                    continue
            filtrados.append(p)

        self.plugins_filtrados = self._ordenar_plugins(filtrados)
        self._poblar_tabla()

        en_cache = self._contar_en_cache()
        total_detectados = len(self.plugins)
        mostrados = len(self.plugins_filtrados)
        self.lbl_contador_cache.configure(text=f"{en_cache} / {total_detectados} CACHÉ")
        self.lbl_resumen_catalogo.configure(
            text=f"CATÁLOGO · {mostrados} MOSTRADOS / {total_detectados} DETECTADOS · {en_cache} EN CACHÉ LOCAL"
        )

    def _poblar_tabla(self) -> None:
        seleccion_actual = self._obtener_plugin_seleccionado()
        clave_sel = seleccion_actual.get("ruta") if seleccion_actual else None

        self.tree.delete(*self.tree.get_children())
        for idx, p in enumerate(self.plugins_filtrados):
            ruta_mini = p.get("miniatura") or obtener_ruta_miniatura(p, self.miniaturas_dir)
            tiene_mini = bool(ruta_mini and os.path.isfile(ruta_mini) and os.path.getsize(ruta_mini) > 0)
            estado_mini = "En caché (.png)" if tiene_mini else "Sin miniatura (pendiente)"
            fav_txt = "★" if p.get("favorito") else ""
            tag = "par" if idx % 2 == 0 else "impar"

            iid = str(idx)
            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    p.get("nombre", ""),
                    p.get("fabricante", "Desconocido"),
                    p.get("categoria", "OTRO"),
                    p.get("formato", ""),
                    p.get("arquitectura", ""),
                    estado_mini,
                    fav_txt,
                ),
                tags=(tag,),
            )
            if clave_sel and p.get("ruta") == clave_sel:
                self.tree.selection_set(iid)
                self.tree.see(iid)

    def _obtener_plugin_seleccionado(self) -> dict | None:
        sel = self.tree.selection()
        if not sel:
            return None
        try:
            idx = int(sel[0])
            if 0 <= idx < len(self.plugins_filtrados):
                return self.plugins_filtrados[idx]
        except ValueError:
            pass
        return None

    def _on_seleccion_tabla(self, _event=None) -> None:
        plugin = self._obtener_plugin_seleccionado()
        if not plugin:
            return

        self.lbl_det_nombre.configure(text=plugin.get("nombre", "—"))
        self.lbl_det_fabricante.configure(text=f"Fabricante: {plugin.get('fabricante', 'Desconocido')}")
        self.lbl_det_meta.configure(text=f"Formato: {plugin.get('formato', '—')} · Arq: {plugin.get('arquitectura', '—')}")
        self.var_det_categoria.set(plugin.get("categoria", "OTRO"))
        self.btn_det_fav.configure(
            text="★ EN FAVORITOS" if plugin.get("favorito") else "☆ MARCAR FAVORITO"
        )
        self.lbl_det_ruta.configure(text=plugin.get("ruta", ""))

        ruta_mini = plugin.get("miniatura") or obtener_ruta_miniatura(plugin, self.miniaturas_dir)
        if not (ruta_mini and os.path.isfile(ruta_mini) and os.path.getsize(ruta_mini) > 0):
            if crear_miniatura_local_respaldo(plugin, ruta_mini):
                plugin["miniatura"] = ruta_mini

        self._mostrar_imagen_inspector(ruta_mini)

    def _mostrar_imagen_inspector(self, ruta_img: str) -> None:
        if PIL_DISPONIBLE and Image is not None and ImageTk is not None and ruta_img and os.path.isfile(ruta_img):
            try:
                with Image.open(ruta_img) as im:
                    copia = im.copy()
                    copia.thumbnail((224, 132))
                    foto = ImageTk.PhotoImage(copia)
                self._foto_preview = foto
                self.lbl_preview_img.configure(image=self._foto_preview, text="")
                return
            except Exception:
                pass
        self._foto_preview = None
        self.lbl_preview_img.configure(image="", text="Sin vista previa disponible")

    def _on_doble_clic_tabla(self, _event=None) -> None:
        plugin = self._obtener_plugin_seleccionado()
        if not plugin:
            return
        actual = plugin.get("categoria", "OTRO")
        idx = CATEGORIAS.index(actual) if actual in CATEGORIAS else len(CATEGORIAS) - 1
        plugin["categoria"] = CATEGORIAS[(idx + 1) % len(CATEGORIAS)]
        self._guardar_catalogo()
        self._aplicar_filtros()
        self._on_seleccion_tabla()

    def _cambiar_categoria_seleccionada(self, _event=None) -> None:
        plugin = self._obtener_plugin_seleccionado()
        if not plugin:
            return
        plugin["categoria"] = self.var_det_categoria.get()
        self._guardar_catalogo()
        self._aplicar_filtros()
        self._on_seleccion_tabla()

    def _alternar_favorito_seleccionado(self) -> None:
        plugin = self._obtener_plugin_seleccionado()
        if not plugin:
            return
        plugin["favorito"] = not bool(plugin.get("favorito"))
        self._guardar_catalogo()
        self._aplicar_filtros()
        self._on_seleccion_tabla()

    def _examinar_carpeta(self) -> None:
        carpeta = filedialog.askdirectory(
            title="Seleccionar carpeta de plugins VST",
            initialdir=self.var_ruta_actual.get() or "C:\\",
        )
        if carpeta:
            normalizada = os.path.normpath(carpeta)
            if normalizada not in self.rutas_vst:
                self.rutas_vst.insert(0, normalizada)
            self.var_ruta_actual.set(normalizada)
            self._guardar_catalogo()

    def _abrir_config_portable(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("RHAM SCAN VST v1.2 - Configuración")
        win.geometry("650x500")
        win.minsize(580, 460)
        win.configure(bg="#111317")
        win.transient(self.root)
        win.grab_set()

        frame = tk.Frame(win, bg="#111317", padx=16, pady=14)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)

        tk.Label(
            frame,
            text="CONFIGURACIÓN DEL PORTABLE",
            bg="#111317",
            fg="#38BDF8",
            font=("Segoe UI", 13, "bold"),
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))

        tk.Label(
            frame,
            text="Rutas de escaneo VST:",
            bg="#111317",
            fg="#E6EAF0",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 4))

        rutas_box = tk.Frame(frame, bg="#111317")
        rutas_box.grid(row=2, column=0, columnspan=2, sticky="ew")
        rutas_box.columnconfigure(0, weight=1)

        listbox = tk.Listbox(
            rutas_box,
            bg="#181C23",
            fg="#E6EAF0",
            selectbackground="#9A3F0C",
            selectforeground="#FFFFFF",
            highlightbackground="#323946",
            highlightthickness=1,
            relief="flat",
            font=("Segoe UI", 9),
            height=4,
        )
        listbox.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        for r in self.rutas_vst:
            listbox.insert(tk.END, r)

        btn_rutas = tk.Frame(rutas_box, bg="#111317")
        btn_rutas.grid(row=0, column=1, sticky="ns")

        def agregar_ruta() -> None:
            c = filedialog.askdirectory(title="Añadir carpeta VST")
            if c:
                norm = os.path.normpath(c)
                if norm not in self.rutas_vst:
                    self.rutas_vst.append(norm)
                    listbox.insert(tk.END, norm)

        def quitar_ruta() -> None:
            sel = listbox.curselection()
            if sel and len(self.rutas_vst) > 1:
                idx = sel[0]
                self.rutas_vst.pop(idx)
                listbox.delete(idx)

        tk.Button(
            btn_rutas,
            text="+ AÑADIR",
            bg="#1E232C",
            fg="#E6EAF0",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            width=11,
            pady=6,
            cursor="hand2",
            command=agregar_ruta,
        ).pack(pady=(0, 6))
        tk.Button(
            btn_rutas,
            text="- QUITAR",
            bg="#1E232C",
            fg="#E6EAF0",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            width=11,
            pady=6,
            cursor="hand2",
            command=quitar_ruta,
        ).pack()

        tk.Label(
            frame,
            text="Carpeta de caché local de miniaturas:",
            bg="#111317",
            fg="#E6EAF0",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).grid(row=3, column=0, columnspan=2, sticky="ew", pady=(12, 4))

        var_mini_dir = tk.StringVar(value=self.miniaturas_dir)
        mini_row = tk.Frame(frame, bg="#111317")
        mini_row.grid(row=4, column=0, columnspan=2, sticky="ew")
        mini_row.columnconfigure(0, weight=1)

        tk.Entry(
            mini_row,
            textvariable=var_mini_dir,
            bg="#181C23",
            fg="#E6EAF0",
            relief="flat",
            font=("Segoe UI", 9),
        ).grid(row=0, column=0, sticky="ew", padx=(0, 10), ipady=5)

        def examinar_mini() -> None:
            c = filedialog.askdirectory(title="Seleccionar carpeta de miniaturas", initialdir=var_mini_dir.get() or self.datos_dir)
            if c:
                var_mini_dir.set(os.path.normpath(c))

        tk.Button(
            mini_row,
            text="EXAMINAR...",
            bg="#1E232C",
            fg="#E6EAF0",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=12,
            pady=5,
            cursor="hand2",
            command=examinar_mini,
        ).grid(row=0, column=1)

        tk.Label(
            frame,
            text="DAW de referencia (opcional, dejar en blanco para reporte neutral):",
            bg="#111317",
            fg="#E6EAF0",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).grid(row=5, column=0, columnspan=2, sticky="ew", pady=(12, 4))

        var_daw = tk.StringVar(value=self.daw_referencia)
        tk.Entry(
            frame,
            textvariable=var_daw,
            bg="#181C23",
            fg="#E6EAF0",
            relief="flat",
            font=("Segoe UI", 9),
        ).grid(row=6, column=0, columnspan=2, sticky="ew", ipady=5)

        var_esc_inicio = tk.BooleanVar(value=self.escanear_al_iniciar)
        var_sync_inicio = tk.BooleanVar(value=self.sincronizar_al_iniciar)

        tk.Checkbutton(
            frame,
            text="Escanear carpetas al iniciar",
            variable=var_esc_inicio,
            bg="#111317",
            fg="#E6EAF0",
            selectcolor="#181C23",
            activebackground="#111317",
            activeforeground="#FFFFFF",
            font=("Segoe UI", 9),
        ).grid(row=7, column=0, columnspan=2, sticky="w", pady=(12, 2))

        tk.Checkbutton(
            frame,
            text="Sincronizar miniaturas pendientes al iniciar (si hay red)",
            variable=var_sync_inicio,
            bg="#111317",
            fg="#E6EAF0",
            selectcolor="#181C23",
            activebackground="#111317",
            activeforeground="#FFFFFF",
            font=("Segoe UI", 9),
        ).grid(row=8, column=0, columnspan=2, sticky="w", pady=(2, 12))

        def limpiar_huerfanas() -> None:
            carpeta_objetivo = os.path.normpath(var_mini_dir.get().strip() or self.miniaturas_dir)
            if not os.path.isdir(carpeta_objetivo):
                messagebox.showinfo("Limpiar huérfanas", "La carpeta de miniaturas no existe todavía.")
                return
            validas = {os.path.normcase(os.path.abspath(obtener_ruta_miniatura(p, carpeta_objetivo))) for p in self.plugins}
            for p in self.plugins:
                if p.get("miniatura"):
                    validas.add(os.path.normcase(os.path.abspath(p["miniatura"])))
            eliminadas = 0
            for archivo in os.listdir(carpeta_objetivo):
                ruta_a = os.path.join(carpeta_objetivo, archivo)
                if os.path.isfile(ruta_a):
                    clave_a = os.path.normcase(os.path.abspath(ruta_a))
                    if clave_a not in validas:
                        try:
                            os.remove(ruta_a)
                            eliminadas += 1
                        except Exception:
                            pass
            messagebox.showinfo("Limpiar huérfanas", f"Se eliminaron {eliminadas} miniatura(s) huérfana(s).")
            self._aplicar_filtros()

        def guardar_config() -> None:
            nueva_mini = os.path.normpath(var_mini_dir.get().strip() or self.miniaturas_dir)
            os.makedirs(nueva_mini, exist_ok=True)
            self.miniaturas_dir = nueva_mini
            self.daw_referencia = var_daw.get().strip()
            self.escanear_al_iniciar = bool(var_esc_inicio.get())
            self.sincronizar_al_iniciar = bool(var_sync_inicio.get())
            if self.rutas_vst:
                self.var_ruta_actual.set(self.rutas_vst[0])
            self._guardar_catalogo()
            self._aplicar_filtros()
            win.destroy()

        footer_btns = tk.Frame(frame, bg="#111317")
        footer_btns.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(4, 0))

        tk.Button(
            footer_btns,
            text="LIMPIAR HUÉRFANAS",
            bg="#1E222A",
            fg="#F59E0B",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=12,
            pady=8,
            cursor="hand2",
            command=limpiar_huerfanas,
        ).pack(side="left")

        tk.Button(
            footer_btns,
            text="GUARDAR",
            bg="#B84A0E",
            fg="#FFFFFF",
            activebackground="#D45814",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=18,
            pady=8,
            cursor="hand2",
            command=guardar_config,
        ).pack(side="right")

    def _iniciar_escaneo(self) -> None:
        if self.ocupado:
            return
        self.ocupado = True
        self.btn_escanear.configure(state="disabled", text="ESCANEANDO...")
        self.btn_sync_cache.configure(state="disabled")

        rutas = list(self.rutas_vst)
        permitir_red = (self.modo_cache == "AUTO-CACHE") and (not self.bypass_red)

        def tarea() -> None:
            combinados: list[dict] = []
            try:
                detectados = escanear_rutas_vst(rutas)
                existentes_por_ruta = {
                    os.path.normcase(os.path.abspath(p.get("ruta", ""))): p
                    for p in self.plugins
                    if p.get("ruta")
                }

                for d in detectados:
                    clave = os.path.normcase(os.path.abspath(d["ruta"]))
                    previo = existentes_por_ruta.get(clave)
                    if previo:
                        d["favorito"] = bool(previo.get("favorito", False))
                        if previo.get("categoria") and previo.get("categoria") != "OTRO":
                            d["categoria"] = previo["categoria"]
                        if previo.get("fabricante") and previo.get("fabricante") != "Desconocido":
                            d["fabricante"] = previo["fabricante"]
                        if previo.get("miniatura"):
                            d["miniatura"] = previo["miniatura"]

                    ruta_mini = obtener_ruta_miniatura(d, self.miniaturas_dir)
                    if os.path.isfile(ruta_mini) and os.path.getsize(ruta_mini) > 0:
                        d["miniatura"] = ruta_mini
                    elif crear_miniatura_local_respaldo(d, ruta_mini):
                        d["miniatura"] = ruta_mini

                    combinados.append(d)

                # Si hay red permitida, descargar mejoras online en segundo plano sin bloquear el escaneo
                if permitir_red and combinados:
                    for item in combinados:
                        destino = obtener_ruta_miniatura(item, self.miniaturas_dir)
                        nombre = item.get("nombre", "").strip()
                        fabricante = item.get("fabricante", "").strip()
                        consultas = []
                        if fabricante and fabricante.lower() != "desconocido":
                            consultas.append(f"{nombre} {fabricante} vst plugin")
                        consultas.append(f"{nombre} vst plugin gui")
                        for consulta in consultas:
                            encontrado_url = False
                            for url_img in buscar_urls_imagen_duckduckgo(consulta):
                                if descargar_y_validar_imagen_url(url_img, destino):
                                    item["miniatura"] = destino
                                    encontrado_url = True
                                    break
                            if encontrado_url:
                                break
            finally:
                self.root.after(0, lambda c=combinados: self._finalizar_escaneo(c))

        threading.Thread(target=tarea, daemon=True).start()

    def _finalizar_escaneo(self, combinados: list[dict]) -> None:
        try:
            self.columna_orden = "fabricante"
            self.orden_descendente = False
            self.plugins = self._ordenar_plugins(combinados)
            self._guardar_catalogo()
            self._actualizar_combo_fabricantes()
            self._aplicar_filtros()
        finally:
            self.ocupado = False
            self.btn_escanear.configure(state="normal", text="ESCANEAR CARPETAS")
            self.btn_sync_cache.configure(state="normal")

    def _sincronizar_cache_click(self) -> None:
        if self.ocupado or not self.plugins:
            return
        self.ocupado = True
        self.btn_sync_cache.configure(state="disabled", text="SINCRONIZANDO...")
        self.btn_escanear.configure(state="disabled")

        permitir_red = (self.modo_cache == "AUTO-CACHE") and (not self.bypass_red)

        def tarea() -> None:
            try:
                for p in self.plugins:
                    ruta_mini, ok = obtener_miniatura_plugin(p, self.miniaturas_dir, permitir_red=permitir_red)
                    if ok and ruta_mini:
                        p["miniatura"] = ruta_mini
            finally:
                self.root.after(0, self._finalizar_sync_cache)

        threading.Thread(target=tarea, daemon=True).start()

    def _finalizar_sync_cache(self) -> None:
        try:
            self._guardar_catalogo()
            self._aplicar_filtros()
            self._on_seleccion_tabla()
        finally:
            self.ocupado = False
            self.btn_sync_cache.configure(state="normal", text="↻ SINCRONIZAR CACHÉ")
            self.btn_escanear.configure(state="normal")

    def _exportar_txt(self) -> None:
        if not self.plugins_filtrados:
            messagebox.showinfo("RHAM SCAN VST", "No hay plugins en la vista actual para exportar.")
            return
        destino = filedialog.asksaveasfilename(
            title="Exportar inventario VST a TXT",
            initialdir=self.base_dir,
            initialfile="inventario_vst_rham_v1.2.txt",
            defaultextension=".txt",
            filetypes=[("Archivo de texto", "*.txt"), ("Todos los archivos", "*.*")],
        )
        if not destino:
            return
        try:
            lineas = [
                "RHAM SCAN VST v1.2 - INVENTARIO DE PLUGINS",
                f"Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            ]
            if self.daw_referencia:
                lineas.append(f"DAW de referencia: {self.daw_referencia}")
            lineas.extend([
                f"Total listados: {len(self.plugins_filtrados)}",
                "-" * 72,
            ])
            for p in self.plugins_filtrados:
                fav = "[FAV] " if p.get("favorito") else ""
                lineas.append(
                    f"{fav}{p.get('nombre', '')} | {p.get('fabricante', 'Desconocido')} | "
                    f"{p.get('categoria', 'OTRO')} | {p.get('formato', '')} ({p.get('arquitectura', '')}) | "
                    f"{p.get('ruta', '')}"
                )
            with open(destino, "w", encoding="utf-8") as f:
                f.write("\n".join(lineas) + "\n")
            messagebox.showinfo("RHAM SCAN VST", "Inventario exportado correctamente.")
        except Exception as exc:
            messagebox.showerror("Error al exportar", str(exc))

    def _al_cerrar(self) -> None:
        self._guardar_catalogo()
        self.root.destroy()


def main() -> None:
    habilitar_dpi_windows()
    root = tk.Tk()
    RhamScanVstApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
