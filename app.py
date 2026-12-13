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
from tkinter import filedialog, messagebox, ttk
from urllib.parse import quote_plus
from urllib.request import Request, urlopen


def habilitar_dpi_windows() -> None:
    """Mejora la nitidez y escalado en monitores de Windows."""
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


def obtener_directorio_base() -> str:
    """Devuelve la carpeta donde reside el .exe portable o el script .py."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = obtener_directorio_base()
DATOS_DIR = os.path.join(BASE_DIR, "datos")
MINIATURAS_DIR = os.path.join(DATOS_DIR, "miniaturas")
CATALOGO_JSON = os.path.join(DATOS_DIR, "catalogo.json")

CATEGORIAS = [
    ("TODO", "TODO"),
    ("SYNTH", "SINTETIZADORES E INSTRUMENTOS"),
    ("DYN", "COMPRESORES Y DINÁMICA"),
    ("EQ", "ECUALIZADORES (EQ)"),
    ("SAT", "SATURADORES Y DISTORSIÓN"),
    ("SPACE", "DELAY Y REVERB"),
    ("MOD", "MODULACIÓN Y FX"),
    ("UTIL", "UTILIDADES Y ANÁLISIS"),
    ("OTRO", "OTRO"),
]

RUTAS_POR_DEFECTO = [
    r"C:\Program Files\Common Files\VST3",
    r"C:\Program Files\VstPlugins",
    r"C:\Program Files\Steinberg\VstPlugins",
]

PALETA = {
    "chasis": "#C45714",
    "chasis_oscuro": "#8F3B0B",
    "fondo": "#141619",
    "panel": "#1B1E23",
    "panel_borde": "#2B303A",
    "cian": "#00E5FF",
    "ambar": "#FF9E1B",
    "texto": "#F2F4F7",
    "texto_tenue": "#9AA3B2",
}


def clasificar_categoria_automatica(nombre: str, ruta: str) -> str:
    texto = f"{nombre} {ruta}".lower()
    reglas = [
        ("SYNTH", r"\b(synth|serum|vital|diva|kontakt|piano|keys|bass|drum|sampler|arp|pad|lead|wavetable|moog|prophet|jupiter|omnisphere)\b"),
        ("DYN", r"\b(comp|compressor|limiter|limit|gate|deesser|de-esser|transient|leveler|maximizer|dynamics|bus comp|la-2a|1176|ott)\b"),
        ("EQ", r"\b(eq|equalizer|eq8|pro-q|pultec|maag|kirchhoff|notch|dynamic eq|peq)\b"),
        ("SAT", r"\b(sat|saturat|distort|drive|overdrive|fuzz|tape|tube|clip|clipper|crush|bit|decapitator|radiator|thermionic)\b"),
        ("SPACE", r"\b(reverb|verb|delay|echo|space|hall|plate|spring|chamber|valhalla|echoboy|pro-r)\b"),
        ("MOD", r"\b(chorus|flanger|phaser|phase|tremolo|vibrato|rotary|pitch|shifter|filter|microshift|shaperbox)\b"),
        ("UTIL", r"\b(meter|lufs|analyzer|analyser|tuner|gain|utility|span|youlean|scope|phase meter|loudness)\b"),
    ]
    for clave, patron in reglas:
        if re.search(patron, texto):
            return clave
    return "OTRO"


def inferir_fabricante(nombre: str, ruta: str) -> str:
    partes = os.path.normpath(ruta).split(os.sep)
    fabricantes_conocidos = [
        "FabFilter", "Soundtoys", "Waves", "Native Instruments", "u-he",
        "Xfer", "Valhalla DSP", "Arturia", "iZotope", "Brainworx",
        "Plugin Alliance", "Slate Digital", "Cableguys", "Voxengo", "Youlean",
    ]
    for fab in fabricantes_conocidos:
        if fab.lower() in f"{nombre} {ruta}".lower():
            return fab
    for parte in partes:
        if parte.lower() not in (
            "c:", "program files", "program files (x86)", "common files",
            "vst3", "vstplugins", "steinberg", nombre.lower(),
        ):
            if "." not in parte and len(parte) > 2:
                return parte
    return "Desconocido"


def detectar_arquitectura_pe(ruta_archivo: str) -> str:
    """Lee la cabecera PE de un archivo .dll o .vst3 si es archivo regular para detectar 64-bit o 32-bit."""
    if not os.path.isfile(ruta_archivo):
        return "64-bit"
    try:
        with open(ruta_archivo, "rb") as f:
            if f.read(2) != b"MZ":
                return "64-bit"
            f.seek(0x3C)
            pe_offset = int.from_bytes(f.read(4), "little")
            f.seek(pe_offset)
            if f.read(4) != b"PE\x00\x00":
                return "64-bit"
            f.seek(pe_offset + 24)
            magic = int.from_bytes(f.read(2), "little")
            if magic == 0x20B:
                return "64-bit"
            if magic == 0x10B:
                return "32-bit"
    except OSError:
        pass
    return "64-bit"


def id_miniatura(plugin: dict) -> str:
    base = f"{plugin.get('nombre', '')}_{plugin.get('fabricante', '')}_{plugin.get('formato', '')}"
    digest = hashlib.md5(base.lower().encode("utf-8")).hexdigest()[:12]
    limpio = re.sub(r"[^A-Za-z0-9_-]+", "_", plugin.get("nombre", "plugin")).strip("_")[:28]
    return f"{limpio}_{digest}.png"


class RhamScanVstApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("RHAM SCAN VST v1.0")
        self.root.geometry("1220x780")
        self.root.minsize(980, 620)
        self.root.resizable(True, True)
        self.root.configure(bg=PALETA["chasis"])

        self.plugins: list[dict] = []
        self.rutas_escaneo: list[str] = list(RUTAS_POR_DEFECTO)
        self.carpeta_vst: str = self._carpeta_inicial()
        self.carpeta_cache: str = MINIATURAS_DIR
        self.daw_referencia: str = ""
        self.escanear_al_inicio: bool = False
        self.sincronizar_al_inicio: bool = False

        self.bypass_red: bool = False
        self.solo_local: bool = False
        self.categoria_activa: str = "TODO"

        self._cargar_catalogo()
        os.makedirs(self.carpeta_cache, exist_ok=True)
        for p in self.plugins:
            p["miniatura_ok"] = self._miniatura_existe(p)

        self._construir_ui()
        self.root.bind("<Control-k>", lambda _e: self.entrada_busqueda.focus_set())
        self.root.bind("<Control-K>", lambda _e: self.entrada_busqueda.focus_set())
        self._refrescar_vista()

        if self.escanear_al_inicio:
            self.root.after(150, self.escanear_plugins)
        elif self.sincronizar_al_inicio:
            self.root.after(200, self.sincronizar_miniaturas_async)

    def _carpeta_inicial(self) -> str:
        for ruta in RUTAS_POR_DEFECTO:
            if os.path.isdir(ruta):
                return ruta
        return RUTAS_POR_DEFECTO[0]

    def _cargar_catalogo(self) -> None:
        if os.path.isfile(CATALOGO_JSON):
            try:
                with open(CATALOGO_JSON, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.carpeta_vst = data.get("carpeta_vst") or self.carpeta_vst
                rutas_guardadas = data.get("rutas_escaneo")
                if isinstance(rutas_guardadas, list) and rutas_guardadas:
                    self.rutas_escaneo = [str(r) for r in rutas_guardadas if str(r).strip()]
                cache_guardada = data.get("carpeta_cache")
                if isinstance(cache_guardada, str) and cache_guardada.strip():
                    self.carpeta_cache = cache_guardada.strip()
                self.daw_referencia = str(data.get("daw_referencia", ""))
                self.escanear_al_inicio = bool(data.get("escanear_al_inicio", False))
                self.sincronizar_al_inicio = bool(data.get("sincronizar_al_inicio", False))
                self.bypass_red = bool(data.get("bypass_red", False))
                self.solo_local = bool(data.get("solo_local", False))
                self.plugins = data.get("plugins", [])
            except (OSError, json.JSONDecodeError):
                self.plugins = []

    def _guardar_catalogo(self) -> None:
        os.makedirs(DATOS_DIR, exist_ok=True)
        os.makedirs(self.carpeta_cache, exist_ok=True)
        payload = {
            "version": "1.0",
            "carpeta_vst": self.carpeta_vst,
            "rutas_escaneo": self.rutas_escaneo,
            "carpeta_cache": self.carpeta_cache,
            "daw_referencia": self.daw_referencia,
            "escanear_al_inicio": self.escanear_al_inicio,
            "sincronizar_al_inicio": self.sincronizar_al_inicio,
            "bypass_red": self.bypass_red,
            "solo_local": self.solo_local,
            "plugins": self.plugins,
        }
        with open(CATALOGO_JSON, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)

    def _miniatura_existe(self, plugin: dict) -> bool:
        ruta_img = os.path.join(self.carpeta_cache, id_miniatura(plugin))
        return os.path.isfile(ruta_img) and os.path.getsize(ruta_img) > 0

    def _tiene_conexion(self) -> bool:
        if self.bypass_red or self.solo_local:
            return False
        try:
            with socket.create_connection(("8.8.8.8", 53), timeout=1.5):
                return True
        except OSError:
            return False

    def _construir_ui(self) -> None:
        # Barra superior estilo hardware
        barra_top = tk.Frame(self.root, bg=PALETA["chasis"], padx=10, pady=8)
        barra_top.pack(fill="x")

        tk.Label(
            barra_top,
            text="RHAM  SCAN VST v1.0",
            bg=PALETA["fondo"],
            fg=PALETA["cian"],
            font=("Consolas", 13, "bold"),
            padx=12,
            pady=6,
        ).pack(side="left", padx=(0, 10))

        self.var_busqueda = tk.StringVar()
        self.var_busqueda.trace_add("write", lambda *_: self._refrescar_vista())
        self.entrada_busqueda = tk.Entry(
            barra_top,
            textvariable=self.var_busqueda,
            bg=PALETA["fondo"],
            fg=PALETA["texto"],
            insertbackground=PALETA["cian"],
            relief="flat",
            font=("Segoe UI", 10),
        )
        self.entrada_busqueda.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))

        tk.Label(
            barra_top,
            text="Ctrl K",
            bg=PALETA["panel"],
            fg=PALETA["texto_tenue"],
            font=("Consolas", 9),
            padx=8,
            pady=5,
        ).pack(side="left", padx=(0, 10))

        self.lbl_estado_red = tk.Label(
            barra_top,
            text="● ONLINE",
            bg=PALETA["fondo"],
            fg=PALETA["cian"],
            font=("Consolas", 10, "bold"),
            padx=10,
            pady=6,
        )
        self.lbl_estado_red.pack(side="left", padx=(0, 8))

        self.lbl_cache = tk.Label(
            barra_top,
            text="0 / 0 CACHÉ",
            bg=PALETA["fondo"],
            fg=PALETA["ambar"],
            font=("Consolas", 10, "bold"),
            padx=10,
            pady=6,
        )
        self.lbl_cache.pack(side="left", padx=(0, 8))

        tk.Button(
            barra_top,
            text="⚙ CONFIG",
            command=self.abrir_config,
            bg=PALETA["panel"],
            fg=PALETA["texto"],
            activebackground=PALETA["chasis_oscuro"],
            activeforeground=PALETA["cian"],
            relief="flat",
            font=("Consolas", 10, "bold"),
            padx=10,
            pady=5,
            cursor="hand2",
        ).pack(side="left", padx=(0, 8))

        tk.Button(
            barra_top,
            text="EXPORTAR .TXT",
            command=self.exportar_txt,
            bg=PALETA["chasis_oscuro"],
            fg=PALETA["texto"],
            activebackground=PALETA["cian"],
            activeforeground=PALETA["fondo"],
            relief="flat",
            font=("Consolas", 10, "bold"),
            padx=12,
            pady=5,
            cursor="hand2",
        ).pack(side="right")

        # Cuerpo central: sidebar izquierda + catálogo oscuro
        cuerpo = tk.Frame(self.root, bg=PALETA["chasis"], padx=10, pady=2)
        cuerpo.pack(fill="both", expand=True)

        sidebar = tk.Frame(cuerpo, bg=PALETA["fondo"], width=230, padx=10, pady=10)
        sidebar.pack(side="left", fill="y", padx=(0, 10))
        sidebar.pack_propagate(False)

        tk.Label(
            sidebar,
            text="CATEGORÍAS",
            bg=PALETA["fondo"],
            fg=PALETA["cian"],
            font=("Consolas", 10, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 6))

        self.botones_cat: dict[str, tk.Button] = {}
        for clave, _etiqueta in CATEGORIAS:
            btn = tk.Button(
                sidebar,
                text=clave,
                anchor="w",
                command=lambda c=clave: self._seleccionar_categoria(c),
                bg=PALETA["panel"],
                fg=PALETA["texto"],
                activebackground=PALETA["chasis_oscuro"],
                activeforeground=PALETA["cian"],
                relief="flat",
                font=("Consolas", 9, "bold"),
                padx=8,
                pady=4,
                cursor="hand2",
            )
            btn.pack(fill="x", pady=2)
            self.botones_cat[clave] = btn

        ttk.Separator(sidebar, orient="horizontal").pack(fill="x", pady=8)

        tk.Label(
            sidebar,
            text="FORMATO",
            bg=PALETA["fondo"],
            fg=PALETA["ambar"],
            font=("Consolas", 9, "bold"),
            anchor="w",
        ).pack(fill="x")
        self.combo_formato = ttk.Combobox(sidebar, values=["TODO", "VST3", "VST2", "VST"], state="readonly")
        self.combo_formato.set("TODO")
        self.combo_formato.bind("<<ComboboxSelected>>", lambda _e: self._refrescar_vista())
        self.combo_formato.pack(fill="x", pady=(2, 8))

        tk.Label(
            sidebar,
            text="ARQUITECTURA",
            bg=PALETA["fondo"],
            fg=PALETA["ambar"],
            font=("Consolas", 9, "bold"),
            anchor="w",
        ).pack(fill="x")
        self.combo_arq = ttk.Combobox(sidebar, values=["TODO", "64-bit", "32-bit"], state="readonly")
        self.combo_arq.set("TODO")
        self.combo_arq.bind("<<ComboboxSelected>>", lambda _e: self._refrescar_vista())
        self.combo_arq.pack(fill="x", pady=(2, 8))

        tk.Label(
            sidebar,
            text="FABRICANTE",
            bg=PALETA["fondo"],
            fg=PALETA["ambar"],
            font=("Consolas", 9, "bold"),
            anchor="w",
        ).pack(fill="x")
        self.combo_fabricante = ttk.Combobox(sidebar, values=["TODO"], state="readonly")
        self.combo_fabricante.set("TODO")
        self.combo_fabricante.bind("<<ComboboxSelected>>", lambda _e: self._refrescar_vista())
        self.combo_fabricante.pack(fill="x", pady=(2, 8))

        self.var_favoritos = tk.BooleanVar(value=False)
        tk.Checkbutton(
            sidebar,
            text="★ SOLO FAVORITOS",
            variable=self.var_favoritos,
            command=self._refrescar_vista,
            bg=PALETA["fondo"],
            fg=PALETA["cian"],
            selectcolor=PALETA["panel"],
            activebackground=PALETA["fondo"],
            activeforeground=PALETA["cian"],
            font=("Consolas", 9, "bold"),
        ).pack(anchor="w", pady=(4, 0))

        # Panel derecho: cabecera de catálogo + tabla con scrollbars
        panel_der = tk.Frame(cuerpo, bg=PALETA["fondo"], padx=12, pady=10)
        panel_der.pack(side="left", fill="both", expand=True)

        cab_cat = tk.Frame(panel_der, bg=PALETA["fondo"])
        cab_cat.pack(fill="x", pady=(0, 8))

        self.lbl_resumen_cat = tk.Label(
            cab_cat,
            text="CATÁLOGO · 0 PLUGINS DETECTADOS",
            bg=PALETA["fondo"],
            fg=PALETA["texto"],
            font=("Consolas", 11, "bold"),
        )
        self.lbl_resumen_cat.pack(side="left")

        tk.Button(
            cab_cat,
            text="↻ SINCRONIZAR CACHÉ",
            command=self.sincronizar_miniaturas_async,
            bg=PALETA["panel"],
            fg=PALETA["cian"],
            relief="flat",
            font=("Consolas", 9, "bold"),
            padx=10,
            pady=4,
            cursor="hand2",
        ).pack(side="right")

        contenedor_tabla = tk.Frame(panel_der, bg=PALETA["fondo"])
        contenedor_tabla.pack(fill="both", expand=True)

        columnas = ("nombre", "fabricante", "categoria", "formato", "arq", "miniatura", "fav")
        self.tabla = ttk.Treeview(contenedor_tabla, columns=columnas, show="headings", height=18)
        encabezados = {
            "nombre": "PLUGIN VST",
            "fabricante": "FABRICANTE",
            "categoria": "CATEGORÍA",
            "formato": "FORMATO",
            "arq": "ARQ",
            "miniatura": "MINIATURA",
            "fav": "FAV",
        }
        anchos = {
            "nombre": 250,
            "fabricante": 150,
            "categoria": 110,
            "formato": 80,
            "arq": 75,
            "miniatura": 175,
            "fav": 55,
        }
        for col in columnas:
            self.tabla.heading(col, text=encabezados[col])
            self.tabla.column(col, width=anchos[col], anchor="w")

        scroll_y = ttk.Scrollbar(contenedor_tabla, orient="vertical", command=self.tabla.yview)
        scroll_x = ttk.Scrollbar(contenedor_tabla, orient="horizontal", command=self.tabla.xview)
        self.tabla.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)

        self.tabla.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")
        contenedor_tabla.rowconfigure(0, weight=1)
        contenedor_tabla.columnconfigure(0, weight=1)

        self.tabla.bind("<Double-1>", self._ciclar_categoria_seleccionada)

        # Barra inferior estilo hardware (RUTA VST, AUTO-CACHE, SOLO-LOCAL, ESCANEAR, BYPASS RED)
        barra_bot = tk.Frame(self.root, bg=PALETA["chasis"], padx=10, pady=8)
        barra_bot.pack(fill="x")

        tk.Label(
            barra_bot,
            text="RUTA VST:",
            bg=PALETA["chasis"],
            fg=PALETA["texto"],
            font=("Consolas", 9, "bold"),
        ).pack(side="left", padx=(0, 6))

        self.var_ruta = tk.StringVar(value=self.carpeta_vst)
        tk.Entry(
            barra_bot,
            textvariable=self.var_ruta,
            bg=PALETA["fondo"],
            fg=PALETA["texto"],
            relief="flat",
            font=("Consolas", 9),
            width=30,
        ).pack(side="left", ipady=4, padx=(0, 6))

        tk.Button(
            barra_bot,
            text="EXAMINAR...",
            command=self.elegir_carpeta,
            bg=PALETA["panel"],
            fg=PALETA["texto"],
            relief="flat",
            font=("Consolas", 9, "bold"),
            padx=8,
            pady=4,
            cursor="hand2",
        ).pack(side="left", padx=(0, 8))

        tk.Button(
            barra_bot,
            text="ESCANEAR CARPETAS",
            command=self.escanear_plugins,
            bg=PALETA["fondo"],
            fg=PALETA["cian"],
            relief="flat",
            font=("Consolas", 10, "bold"),
            padx=12,
            pady=5,
            cursor="hand2",
        ).pack(side="left", padx=(0, 8))

        self.btn_auto_cache = tk.Button(
            barra_bot,
            text="AUTO-CACHE",
            command=self._activar_auto_cache,
            bg=PALETA["panel"],
            fg=PALETA["cian"],
            relief="flat",
            font=("Consolas", 9, "bold"),
            padx=8,
            pady=4,
            cursor="hand2",
        )
        self.btn_auto_cache.pack(side="left", padx=(0, 6))

        self.btn_solo_local = tk.Button(
            barra_bot,
            text="SOLO-LOCAL",
            command=self._alternar_solo_local,
            bg=PALETA["panel"],
            fg=PALETA["texto"],
            relief="flat",
            font=("Consolas", 9, "bold"),
            padx=8,
            pady=4,
            cursor="hand2",
        )
        self.btn_solo_local.pack(side="left", padx=(0, 8))

        tk.Button(
            barra_bot,
            text="★ FAV",
            command=self._alternar_favorito_seleccionado,
            bg=PALETA["panel"],
            fg=PALETA["ambar"],
            relief="flat",
            font=("Consolas", 9, "bold"),
            padx=8,
            pady=4,
            cursor="hand2",
        ).pack(side="left", padx=(0, 8))

        self.btn_bypass = tk.Button(
            barra_bot,
            text="BYPASS RED: OFF",
            command=self._alternar_bypass_red,
            bg=PALETA["panel"],
            fg=PALETA["ambar"],
            relief="flat",
            font=("Consolas", 9, "bold"),
            padx=10,
            pady=4,
            cursor="hand2",
        )
        self.btn_bypass.pack(side="right")

    def abrir_config(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("RHAM SCAN VST v1.0 - Configuración")
        win.geometry("620x460")
        win.configure(bg=PALETA["fondo"])
        win.transient(self.root)
        win.grab_set()

        tk.Label(
            win,
            text="CONFIGURACIÓN DEL PORTABLE",
            bg=PALETA["fondo"],
            fg=PALETA["cian"],
            font=("Consolas", 12, "bold"),
        ).pack(anchor="w", padx=16, pady=(14, 8))

        tk.Label(
            win,
            text="Rutas de escaneo VST:",
            bg=PALETA["fondo"],
            fg=PALETA["texto"],
            font=("Consolas", 9, "bold"),
        ).pack(anchor="w", padx=16)

        marco_rutas = tk.Frame(win, bg=PALETA["fondo"])
        marco_rutas.pack(fill="x", padx=16, pady=4)

        lista_rutas = tk.Listbox(
            marco_rutas,
            bg=PALETA["panel"],
            fg=PALETA["texto"],
            selectbackground=PALETA["chasis_oscuro"],
            relief="flat",
            height=5,
            font=("Consolas", 9),
        )
        lista_rutas.pack(side="left", fill="x", expand=True)
        for r in self.rutas_escaneo:
            lista_rutas.insert("end", r)

        btns_rutas = tk.Frame(marco_rutas, bg=PALETA["fondo"])
        btns_rutas.pack(side="left", padx=(8, 0))

        def agregar_ruta():
            sel = filedialog.askdirectory(initialdir=self.carpeta_vst or "C:\\")
            if sel and sel not in self.rutas_escaneo:
                self.rutas_escaneo.append(sel)
                lista_rutas.insert("end", sel)

        def quitar_ruta():
            cur = lista_rutas.curselection()
            if cur:
                idx = cur[0]
                lista_rutas.delete(idx)
                del self.rutas_escaneo[idx]

        tk.Button(
            btns_rutas, text="+ AÑADIR", command=agregar_ruta,
            bg=PALETA["panel"], fg=PALETA["cian"], relief="flat",
            font=("Consolas", 8, "bold"), padx=8, pady=4, cursor="hand2",
        ).pack(fill="x", pady=(0, 4))
        tk.Button(
            btns_rutas, text="- QUITAR", command=quitar_ruta,
            bg=PALETA["panel"], fg=PALETA["ambar"], relief="flat",
            font=("Consolas", 8, "bold"), padx=8, pady=4, cursor="hand2",
        ).pack(fill="x")

        tk.Label(
            win,
            text="Carpeta de caché local de miniaturas:",
            bg=PALETA["fondo"],
            fg=PALETA["texto"],
            font=("Consolas", 9, "bold"),
        ).pack(anchor="w", padx=16, pady=(10, 2))

        marco_cache = tk.Frame(win, bg=PALETA["fondo"])
        marco_cache.pack(fill="x", padx=16)

        var_cache = tk.StringVar(value=self.carpeta_cache)
        tk.Entry(
            marco_cache, textvariable=var_cache, bg=PALETA["panel"],
            fg=PALETA["texto"], relief="flat", font=("Consolas", 9),
        ).pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 8))

        def elegir_cache():
            sel = filedialog.askdirectory(initialdir=var_cache.get() or BASE_DIR)
            if sel:
                var_cache.set(sel)

        tk.Button(
            marco_cache, text="EXAMINAR...", command=elegir_cache,
            bg=PALETA["panel"], fg=PALETA["texto"], relief="flat",
            font=("Consolas", 8, "bold"), padx=8, pady=4, cursor="hand2",
        ).pack(side="left")

        tk.Label(
            win,
            text="DAW de referencia (opcional, dejar en blanco para reporte neutral):",
            bg=PALETA["fondo"],
            fg=PALETA["texto"],
            font=("Consolas", 9, "bold"),
        ).pack(anchor="w", padx=16, pady=(10, 2))

        var_daw = tk.StringVar(value=self.daw_referencia)
        tk.Entry(
            win, textvariable=var_daw, bg=PALETA["panel"],
            fg=PALETA["texto"], relief="flat", font=("Consolas", 9),
        ).pack(fill="x", padx=16, ipady=4)

        var_scan_ini = tk.BooleanVar(value=self.escanear_al_inicio)
        var_sync_ini = tk.BooleanVar(value=self.sincronizar_al_inicio)

        tk.Checkbutton(
            win, text="Escanear carpetas al iniciar", variable=var_scan_ini,
            bg=PALETA["fondo"], fg=PALETA["texto"], selectcolor=PALETA["panel"],
            activebackground=PALETA["fondo"], font=("Consolas", 9),
        ).pack(anchor="w", padx=16, pady=(10, 2))

        tk.Checkbutton(
            win, text="Sincronizar miniaturas pendientes al iniciar (si hay red)", variable=var_sync_ini,
            bg=PALETA["fondo"], fg=PALETA["texto"], selectcolor=PALETA["panel"],
            activebackground=PALETA["fondo"], font=("Consolas", 9),
        ).pack(anchor="w", padx=16)

        def limpiar_huerfanas():
            os.makedirs(var_cache.get() or MINIATURAS_DIR, exist_ok=True)
            validos = {id_miniatura(p) for p in self.plugins}
            eliminados = 0
            for archivo in os.listdir(var_cache.get() or MINIATURAS_DIR):
                if archivo not in validos:
                    try:
                        os.remove(os.path.join(var_cache.get() or MINIATURAS_DIR, archivo))
                        eliminados += 1
                    except OSError:
                        pass
            self._refrescar_vista()
            messagebox.showinfo("RHAM SCAN VST", f"Miniaturas huérfanas eliminadas: {eliminados}")

        def guardar_y_cerrar():
            self.rutas_escaneo = list(lista_rutas.get(0, "end"))
            if self.rutas_escaneo:
                self.carpeta_vst = self.rutas_escaneo[0]
                self.var_ruta.set(self.carpeta_vst)
            nueva_cache = var_cache.get().strip() or MINIATURAS_DIR
            self.carpeta_cache = nueva_cache
            os.makedirs(self.carpeta_cache, exist_ok=True)
            self.daw_referencia = var_daw.get().strip()
            self.escanear_al_inicio = var_scan_ini.get()
            self.sincronizar_al_inicio = var_sync_ini.get()
            for p in self.plugins:
                p["miniatura_ok"] = self._miniatura_existe(p)
            self._guardar_catalogo()
            self._refrescar_vista()
            win.destroy()

        pie = tk.Frame(win, bg=PALETA["fondo"])
        pie.pack(fill="x", padx=16, pady=14)

        tk.Button(
            pie, text="LIMPIAR HUÉRFANAS", command=limpiar_huerfanas,
            bg=PALETA["panel"], fg=PALETA["ambar"], relief="flat",
            font=("Consolas", 9, "bold"), padx=10, pady=5, cursor="hand2",
        ).pack(side="left")

        tk.Button(
            pie, text="GUARDAR", command=guardar_y_cerrar,
            bg=PALETA["chasis"], fg=PALETA["texto"], relief="flat",
            font=("Consolas", 9, "bold"), padx=14, pady=5, cursor="hand2",
        ).pack(side="right")

    def elegir_carpeta(self) -> None:
        seleccion = filedialog.askdirectory(initialdir=self.var_ruta.get() or "C:\\")
        if seleccion:
            self.carpeta_vst = seleccion
            self.var_ruta.set(seleccion)
            if seleccion not in self.rutas_escaneo:
                self.rutas_escaneo.insert(0, seleccion)
            self._guardar_catalogo()

    def escanear_plugins(self) -> None:
        carpeta_principal = self.var_ruta.get().strip() or self.carpeta_vst
        rutas_a_escanear: list[str] = []
        if carpeta_principal:
            rutas_a_escanear.append(carpeta_principal)
        for r in self.rutas_escaneo:
            if r and r not in rutas_a_escanear:
                rutas_a_escanear.append(r)

        rutas_validas = [r for r in rutas_a_escanear if os.path.isdir(r)]
        if not rutas_validas:
            messagebox.showwarning("RHAM SCAN VST", f"Ninguna carpeta válida encontrada:\n{carpeta_principal}")
            return

        self.carpeta_vst = rutas_validas[0]
        self.var_ruta.set(self.carpeta_vst)
        existentes = {p.get("ruta"): p for p in self.plugins}
        encontrados: list[dict] = []
        vistos: set[str] = set()

        for carpeta in rutas_validas:
            for raiz, dirs, archivos in os.walk(carpeta):
                for d in list(dirs):
                    if d.lower().endswith(".vst3"):
                        ruta_full = os.path.abspath(os.path.join(raiz, d))
                        if ruta_full in vistos:
                            dirs.remove(d)
                            continue
                        vistos.add(ruta_full)
                        nombre = os.path.splitext(d)[0]
                        prev = existentes.get(ruta_full, {})
                        plugin = {
                            "nombre": nombre,
                            "fabricante": prev.get("fabricante") or inferir_fabricante(nombre, ruta_full),
                            "categoria": prev.get("categoria") or clasificar_categoria_automatica(nombre, ruta_full),
                            "formato": "VST3",
                            "arquitectura": detectar_arquitectura_pe(ruta_full),
                            "ruta": ruta_full,
                            "favorito": bool(prev.get("favorito", False)),
                        }
                        plugin["miniatura_ok"] = self._miniatura_existe(plugin)
                        encontrados.append(plugin)
                        dirs.remove(d)

                for archivo in archivos:
                    ext = os.path.splitext(archivo)[1].lower()
                    if ext in (".vst3", ".dll"):
                        ruta_full = os.path.abspath(os.path.join(raiz, archivo))
                        if ruta_full in vistos:
                            continue
                        vistos.add(ruta_full)
                        nombre = os.path.splitext(archivo)[0]
                        formato = "VST3" if ext == ".vst3" else "VST2"
                        prev = existentes.get(ruta_full, {})
                        plugin = {
                            "nombre": nombre,
                            "fabricante": prev.get("fabricante") or inferir_fabricante(nombre, ruta_full),
                            "categoria": prev.get("categoria") or clasificar_categoria_automatica(nombre, ruta_full),
                            "formato": formato,
                            "arquitectura": detectar_arquitectura_pe(ruta_full),
                            "ruta": ruta_full,
                            "favorito": bool(prev.get("favorito", False)),
                        }
                        plugin["miniatura_ok"] = self._miniatura_existe(plugin)
                        encontrados.append(plugin)

        self.plugins = encontrados
        self._guardar_catalogo()
        self._refrescar_vista()
        if not self.solo_local and not self.bypass_red:
            self.sincronizar_miniaturas_async()

    def _descargar_miniatura_plugin(self, plugin: dict) -> bool:
        if not self._tiene_conexion():
            return False
        os.makedirs(self.carpeta_cache, exist_ok=True)
        destino = os.path.join(self.carpeta_cache, id_miniatura(plugin))
        consulta = quote_plus(f"{plugin.get('nombre', '')} {plugin.get('fabricante', '')} vst plugin gui")
        url = f"https://duckduckgo.com/?q={consulta}&iax=images&ia=images"
        try:
            req = Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
            with urlopen(req, timeout=4) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
            match = re.search(r"https?://[^\s\"']+\.(?:png|jpg|jpeg|webp)", html, re.IGNORECASE)
            if not match:
                return False
            img_req = Request(match.group(0), headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(img_req, timeout=5) as img_resp:
                data = img_resp.read()
            if len(data) < 512:
                return False
            with open(destino, "wb") as out:
                out.write(data)
            return True
        except Exception:
            return False

    def sincronizar_miniaturas_async(self) -> None:
        if not self.plugins:
            return
        if self.solo_local or self.bypass_red:
            self._refrescar_vista()
            return

        def tarea():
            cambios = False
            for p in self.plugins:
                if self._miniatura_existe(p):
                    if not p.get("miniatura_ok"):
                        p["miniatura_ok"] = True
                        cambios = True
                    continue
                if self._descargar_miniatura_plugin(p):
                    p["miniatura_ok"] = True
                    cambios = True
                else:
                    p["miniatura_ok"] = False

            if cambios:
                self._guardar_catalogo()
            self.root.after(0, self._refrescar_vista)

        threading.Thread(target=tarea, daemon=True).start()

    def _activar_auto_cache(self) -> None:
        self.solo_local = False
        self.bypass_red = False
        self._guardar_catalogo()
        self._refrescar_vista()
        self.sincronizar_miniaturas_async()

    def _alternar_solo_local(self) -> None:
        self.solo_local = not self.solo_local
        if self.solo_local:
            self.bypass_red = False
        self._guardar_catalogo()
        self._refrescar_vista()

    def _alternar_bypass_red(self) -> None:
        self.bypass_red = not self.bypass_red
        if self.bypass_red:
            self.solo_local = False
        self._guardar_catalogo()
        self._refrescar_vista()
        if not self.bypass_red and not self.solo_local:
            self.sincronizar_miniaturas_async()

    def _seleccionar_categoria(self, clave: str) -> None:
        self.categoria_activa = clave
        self._refrescar_vista()

    def _obtener_seleccion_plugin(self) -> dict | None:
        sel = self.tabla.selection()
        if not sel:
            return None
        valores = self.tabla.item(sel[0], "values")
        if not valores:
            return None
        nombre_buscado = valores[0]
        for p in self.plugins:
            if p.get("nombre") == nombre_buscado:
                return p
        return None

    def _alternar_favorito_seleccionado(self) -> None:
        plugin = self._obtener_seleccion_plugin()
        if not plugin:
            return
        plugin["favorito"] = not bool(plugin.get("favorito", False))
        self._guardar_catalogo()
        self._refrescar_vista()

    def _ciclar_categoria_seleccionada(self, _event=None) -> None:
        plugin = self._obtener_seleccion_plugin()
        if not plugin:
            return
        claves = [c for c, _ in CATEGORIAS if c != "TODO"]
        actual = plugin.get("categoria", "OTRO")
        idx = claves.index(actual) if actual in claves else len(claves) - 1
        plugin["categoria"] = claves[(idx + 1) % len(claves)]
        self._guardar_catalogo()
        self._refrescar_vista()

    def _refrescar_vista(self) -> None:
        online = self._tiene_conexion()
        if online:
            self.lbl_estado_red.config(text="● ONLINE", fg=PALETA["cian"])
        else:
            self.lbl_estado_red.config(text="○ OFFLINE", fg=PALETA["ambar"])

        modo_auto = (not self.solo_local) and (not self.bypass_red)
        self.btn_auto_cache.config(
            fg=PALETA["cian"] if modo_auto else PALETA["texto_tenue"],
            bg=PALETA["chasis_oscuro"] if modo_auto else PALETA["panel"],
        )
        self.btn_solo_local.config(
            fg=PALETA["cian"] if self.solo_local else PALETA["texto"],
            bg=PALETA["chasis_oscuro"] if self.solo_local else PALETA["panel"],
        )
        self.btn_bypass.config(
            text="BYPASS RED: ON" if self.bypass_red else "BYPASS RED: OFF",
            fg=PALETA["cian"] if self.bypass_red else PALETA["ambar"],
        )

        conteos_cat = {c: 0 for c, _ in CATEGORIAS if c != "TODO"}
        fabricantes = set()
        cache_ok = 0

        for p in self.plugins:
            existe = self._miniatura_existe(p)
            p["miniatura_ok"] = existe
            if existe:
                cache_ok += 1
            cat = p.get("categoria", "OTRO")
            if cat not in conteos_cat:
                cat = "OTRO"
            conteos_cat[cat] += 1
            if p.get("fabricante"):
                fabricantes.add(p["fabricante"])

        total = len(self.plugins)
        self.lbl_cache.config(text=f"{cache_ok} / {total} CACHÉ")

        for clave, btn in self.botones_cat.items():
            activa = clave == self.categoria_activa
            if clave == "TODO":
                btn.config(
                    text=f"TODO ({total})",
                    bg=PALETA["chasis_oscuro"] if activa else PALETA["panel"],
                    fg=PALETA["cian"] if activa else PALETA["texto"],
                )
            else:
                cnt = conteos_cat.get(clave, 0)
                btn.config(
                    text=f"{clave} ({cnt})",
                    bg=PALETA["chasis_oscuro"] if activa else PALETA["panel"],
                    fg=PALETA["cian"] if activa else PALETA["texto"],
                )

        valores_fab = ["TODO"] + sorted(fabricantes, key=str.lower)
        actual_fab = self.combo_fabricante.get()
        self.combo_fabricante.config(values=valores_fab)
        if actual_fab not in valores_fab:
            self.combo_fabricante.set("TODO")

        consulta = self.var_busqueda.get().strip().lower()
        fmt_sel = self.combo_formato.get()
        arq_sel = self.combo_arq.get()
        fab_sel = self.combo_fabricante.get()
        solo_fav = self.var_favoritos.get()

        filtrados = []
        for p in self.plugins:
            cat = p.get("categoria", "OTRO")
            if self.categoria_activa != "TODO" and cat != self.categoria_activa:
                continue
            if fmt_sel != "TODO" and p.get("formato") != fmt_sel:
                continue
            if arq_sel != "TODO" and p.get("arquitectura") != arq_sel:
                continue
            if fab_sel != "TODO" and p.get("fabricante") != fab_sel:
                continue
            if solo_fav and not p.get("favorito"):
                continue
            if consulta:
                bloque = f"{p.get('nombre', '')} {p.get('fabricante', '')} {p.get('ruta', '')} {cat}".lower()
                if consulta not in bloque:
                    continue
            filtrados.append(p)

        self.lbl_resumen_cat.config(
            text=f"CATÁLOGO · {len(filtrados)} MOSTRADOS / {total} DETECTADOS · {cache_ok} EN CACHÉ LOCAL"
        )

        for item in self.tabla.get_children():
            self.tabla.delete(item)

        for p in filtrados:
            if p.get("miniatura_ok"):
                estado_mini = "Caché local OK"
            elif online:
                estado_mini = "Sin miniatura (pendiente)"
            else:
                estado_mini = "Imagen no disponible"

            self.tabla.insert(
                "",
                "end",
                values=(
                    p.get("nombre", ""),
                    p.get("fabricante", ""),
                    p.get("categoria", "OTRO"),
                    p.get("formato", "VST3"),
                    p.get("arquitectura", "64-bit"),
                    estado_mini,
                    "★" if p.get("favorito") else "",
                ),
            )

    def exportar_txt(self) -> None:
        if not self.plugins:
            messagebox.showinfo("RHAM SCAN VST", "No hay plugins catalogados para exportar.")
            return

        destino = filedialog.asksaveasfilename(
            defaultextension=".txt",
            initialfile="RHAM_SCAN_VST_Inventario.txt",
            filetypes=[("Archivo de texto", "*.txt")],
        )
        if not destino:
            return

        ancho = 80
        linea_eq = "=" * ancho
        linea_guion = "-" * ancho

        total = len(self.plugins)
        cache_ok = sum(1 for p in self.plugins if self._miniatura_existe(p))
        pendientes = total - cache_ok
        fecha_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        so_info = f"{platform.system()} 10/11 ({platform.machine() or 'x64'})"

        etiquetas_cat = dict(CATEGORIAS)
        agrupado: dict[str, list[dict]] = {}
        for p in self.plugins:
            clave = (p.get("categoria") or "OTRO").upper()
            titulo_cat = etiquetas_cat.get(clave, clave)
            agrupado.setdefault(titulo_cat, []).append(p)

        max_nom = max([len(p.get("nombre", "")) for p in self.plugins] + [12])
        max_fab = max([len(p.get("fabricante", "")) for p in self.plugins] + [12])

        lineas = [
            linea_eq,
            "RHAM SCAN VST - REPORTE DE INVENTARIO DE PLUGINS".center(ancho),
            linea_eq,
            f"Fecha de exportación: {fecha_utc}",
            f"Total de plugins catalogados: {total}",
            f"Miniaturas en caché local: {cache_ok} | Miniaturas pendientes (offline): {pendientes}",
            f"Sistema operativo: {so_info}",
        ]
        if self.daw_referencia:
            lineas.append(f"DAW de referencia: {self.daw_referencia}")
        lineas.extend([linea_eq, ""])

        for titulo_cat, items in agrupado.items():
            lineas.append(f"[ {titulo_cat} ] ({len(items)} plugins)")
            lineas.append(linea_guion)
            for item in items:
                nom = item.get("nombre", "Desconocido").ljust(max_nom)
                fab = item.get("fabricante", "Desconocido").ljust(max_fab)
                fmt = item.get("formato", "VST3")
                arq = item.get("arquitectura", "64-bit")
                mini = "[Miniatura: OK]" if self._miniatura_existe(item) else "[Miniatura: Pendiente]"
                lineas.append(f"- {nom} | {fab} | {fmt} ({arq}) | {mini}")
            lineas.append("")

        lineas.append(linea_eq)
        lineas.append("Fin del reporte - Generado por RHAM SCAN VST v1.0")
        lineas.append(linea_eq)

        with open(destino, "w", encoding="utf-8") as f:
            f.write("\n".join(lineas))

        messagebox.showinfo("RHAM SCAN VST", f"Inventario exportado en:\n{destino}")


def main() -> None:
    habilitar_dpi_windows()
    root = tk.Tk()
    RhamScanVstApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
