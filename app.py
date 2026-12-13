import hashlib
import json
import os
import re
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from urllib.parse import quote
from urllib.request import Request, urlopen

try:
    from PIL import Image, ImageTk

    PIL_DISPONIBLE = True
except Exception:
    Image = None
    ImageTk = None
    PIL_DISPONIBLE = False


APP_TITULO = "RHAM SCAN VST v1.4"
COLOR_FONDO = "#0E1116"
COLOR_PANEL = "#15181E"
COLOR_BORDE = "#262B36"
COLOR_TEXTO = "#E6EDF3"
COLOR_MUTED = "#9AA4B2"
COLOR_ACENTO = "#F97316"
COLOR_DESCRIPCION = "#d5f711"

MODELO_IA_DEFECTO = "gemini-3.8-flash"
TAMANO_LOTE_IA = 25
FALLBACK_HONESTO = "Módulo o efecto de audio (sin detalle confirmado)"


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
    }
    if cat in mapa_cat:
        return mapa_cat[cat]
    if fmt:
        return f"Plugin {fmt} para procesamiento o generación de audio en sesión."
    return FALLBACK_HONESTO


def describir_lote_gemini(
    lote_plugins: list[dict],
    api_key: str,
    modelo: str = MODELO_IA_DEFECTO,
    app_titulo: str = APP_TITULO,
) -> dict[str, str]:
    api_key = (api_key or "").strip()
    modelo = (modelo or MODELO_IA_DEFECTO).strip()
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
        "(máximo 15 palabras, sin saltos de línea) de qué hace ese plugin VST. "
        f"Si no tienes certeza de qué hace un plugin, usa exactamente: '{FALLBACK_HONESTO}'. "
        "No inventes funciones ni agregues texto fuera del JSON.\n"
        f"Plugins: {json.dumps(items, ensure_ascii=False)}"
    )

    url = (
        f"[https://generativelanguage.googleapis.com/v1beta/models/](https://generativelanguage.googleapis.com/v1beta/models/)"
        f"{quote(modelo, safe='')}:generateContent?key={quote(api_key, safe='')}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2},
    }

    req = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": f"{app_titulo}/1.0"},
        method="POST",
    )

    with urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    partes = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
    texto_resp = "".join(str(pt.get("text", "")) for pt in partes if isinstance(pt, dict))
    mapa_id = _extraer_json_objeto(texto_resp)

    resultado: dict[str, str] = {}
    for idx, p in enumerate(lote_plugins):
        clave_ruta = str(p.get("ruta") or p.get("nombre") or "")
        valor = str(mapa_id.get(str(idx), "")).strip()
        valor = re.sub(r"\s+", " ", valor)
        if valor:
            resultado[clave_ruta] = valor
    return resultado


def _http_get_json(url: str, app_titulo: str = APP_TITULO, timeout: int = 10) -> dict:
    req = Request(url, headers={"User-Agent": f"{app_titulo} (open-catalog-lookup)"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def buscar_y_descargar_miniatura(
    plugin: dict,
    dest_dir: str,
    app_titulo: str = APP_TITULO,
) -> str:
    if not PIL_DISPONIBLE:
        return ""
    os.makedirs(dest_dir, exist_ok=True)

    nombre = str(plugin.get("nombre") or "").strip()
    fabricante = str(plugin.get("fabricante") or "").strip()
    if not nombre:
        return ""

    query = f"{nombre} {fabricante}".strip() if fabricante and fabricante.lower() != "desconocido" else nombre
    semilla = hashlib.md5(f"{nombre}|{fabricante}".encode("utf-8")).hexdigest()[:12]
    salida_png = os.path.join(dest_dir, f"vst_{semilla}.png")

    if os.path.isfile(salida_png):
        try:
            with Image.open(salida_png) as im:
                im.verify()
            return salida_png
        except Exception:
            try:
                os.remove(salida_png)
            except Exception:
                pass

    candidatos_url: list[str] = []

    try:
        ov_url = f"[https://api.openverse.org/v1/images/?q=](https://api.openverse.org/v1/images/?q=){quote(query)}&page_size=5"
        ov_data = _http_get_json(ov_url, app_titulo=app_titulo, timeout=8)
        for item in ov_data.get("results") or []:
            u = item.get("url") or item.get("thumbnail")
            if isinstance(u, str) and u.startswith("http"):
                candidatos_url.append(u)
    except Exception:
        pass

    if not candidatos_url:
        try:
            wm_url = (
                "[https://commons.wikimedia.org/w/api.php?action=query&list=search](https://commons.wikimedia.org/w/api.php?action=query&list=search)"
                f"&srsearch={quote(query)}&srnamespace=6&format=json&srlimit=5"
            )
            wm_data = _http_get_json(wm_url, app_titulo=app_titulo, timeout=8)
            for hit in (wm_data.get("query") or {}).get("search") or []:
                titulo = str(hit.get("title") or "")
                if not titulo:
                    continue
                info_url = (
                    "[https://commons.wikimedia.org/w/api.php?action=query](https://commons.wikimedia.org/w/api.php?action=query)"
                    f"&titles={quote(titulo)}&prop=imageinfo&iiprop=url&format=json"
                )
                info_data = _http_get_json(info_url, app_titulo=app_titulo, timeout=8)
                pages = (info_data.get("query") or {}).get("pages") or {}
                for page in pages.values():
                    for ii in page.get("imageinfo") or []:
                        u = ii.get("url")
                        if isinstance(u, str) and u.startswith("http"):
                            candidatos_url.append(u)
        except Exception:
            pass

    for u in candidatos_url[:4]:
        tmp_path = salida_png + ".tmp"
        try:
            req = Request(u, headers={"User-Agent": f"{app_titulo}/1.0"})
            with urlopen(req, timeout=10) as resp:
                raw = resp.read(5 * 1024 * 1024)
            with open(tmp_path, "wb") as f:
                f.write(raw)
            with Image.open(tmp_path) as im:
                im.verify()
            with Image.open(tmp_path) as im:
                rgb = im.convert("RGB")
                rgb.thumbnail((320, 200))
                rgb.save(salida_png, format="PNG")
            try:
                os.remove(tmp_path)
            except Exception:
                pass
            return salida_png
        except Exception:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except Exception:
                pass

    return ""


class RhamScanVstApp:
    CATEGORIAS = ["AUTO", "EQ", "DYN", "SPACE", "MOD", "SAT", "SYNTH", "UTIL", "OTRO"]

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_TITULO)
        self.root.geometry("1160x720")
        self.root.minsize(920, 580)
        self.root.configure(bg=COLOR_FONDO)

        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self.datos_dir = os.path.join(self.base_dir, "datos")
        self.miniaturas_dir = os.path.join(self.datos_dir, "miniaturas")
        self.catalogo_path = os.path.join(self.datos_dir, "catalogo.json")
        self.config_path = os.path.join(self.datos_dir, "config_ia.json")

        os.makedirs(self.datos_dir, exist_ok=True)
        os.makedirs(self.miniaturas_dir, exist_ok=True)

        self.config_ia = self._cargar_config_ia()
        self.plugins: list[dict] = []
        self.plugins_visibles: list[dict] = []
        self.ruta_a_plugin: dict[str, dict] = {}
        self.plugin_seleccionado: dict | None = None
        self._photo_cache = None
        self._ocupado = False

        self.var_busqueda = tk.StringVar()
        self.var_cat_filtro = tk.StringVar(value="TODAS")
        self.var_solo_fav = tk.BooleanVar(value=False)
        self.var_solo_local = tk.BooleanVar(value=False)
        self.var_bypass_red = tk.BooleanVar(value=False)
        self.var_categoria_det = tk.StringVar(value="AUTO")
        self.var_estado = tk.StringVar(value="Listo.")

        self.var_busqueda.trace_add("write", lambda *_: self._refrescar_tabla())
        self.var_cat_filtro.trace_add("write", lambda *_: self._refrescar_tabla())

        self._construir_ui()
        self._cargar_catalogo()
        self._refrescar_tabla()

    def _cargar_config_ia(self) -> dict:
        cfg = {"api_key_ia": "", "modelo_ia": MODELO_IA_DEFECTO}
        if os.path.isfile(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    cfg["api_key_ia"] = str(data.get("api_key_ia") or "").strip()
                    cfg["modelo_ia"] = (
                        str(data.get("modelo_ia") or MODELO_IA_DEFECTO).strip() or MODELO_IA_DEFECTO
                    )
            except Exception:
                pass
        return cfg

    def _guardar_config_ia(self):
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(self.config_ia, f, ensure_ascii=False, indent=2)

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
                item = {
                    "nombre": str(p.get("nombre") or "Plugin sin nombre"),
                    "fabricante": str(p.get("fabricante") or "Desconocido"),
                    "categoria": str(p.get("categoria") or "AUTO"),
                    "formato": str(p.get("formato") or "VST3"),
                    "arquitectura": str(p.get("arquitectura") or "64-bit"),
                    "ruta": str(p.get("ruta") or ""),
                    "favorito": bool(p.get("favorito", False)),
                    "miniatura": str(p.get("miniatura") or ""),
                    "descripcion": str(p.get("descripcion") or ""),
                }
                self.plugins.append(item)
                clave = item["ruta"] or item["nombre"]
                self.ruta_a_plugin[clave] = item
        except Exception as e:
            self.var_estado.set(f"Error al leer catálogo: {e}")

    def _guardar_catalogo(self):
        os.makedirs(self.datos_dir, exist_ok=True)
        payload = {"version": "1.4", "plugins": self.plugins}
        with open(self.catalogo_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    def _construir_ui(self):
        top = tk.Frame(
            self.root,
            bg=COLOR_PANEL,
            padx=12,
            pady=8,
            highlightthickness=1,
            highlightbackground=COLOR_BORDE,
        )
        top.pack(fill=tk.X)

        tk.Label(
            top, text=APP_TITULO, bg=COLOR_PANEL, fg=COLOR_ACENTO, font=("Segoe UI", 12, "bold")
        ).pack(side=tk.LEFT)

        tk.Button(
            top,
            text="ESCANEAR CARPETA",
            bg=COLOR_ACENTO,
            fg="#111111",
            activebackground="#FB923C",
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
            command=self._escanear_carpeta,
        ).pack(side=tk.LEFT, padx=(14, 6))

        tk.Button(
            top,
            text="DESC. IA (LOTES 25)",
            bg="#1E2430",
            fg=COLOR_DESCRIPCION,
            activebackground="#2A3140",
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
            command=self._sincronizar_descripciones_lotes,
        ).pack(side=tk.LEFT, padx=4)

        tk.Button(
            top,
            text="MINIATURAS AUTO",
            bg="#1E2430",
            fg=COLOR_TEXTO,
            activebackground="#2A3140",
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
            command=self._sincronizar_miniaturas_auto,
        ).pack(side=tk.LEFT, padx=4)

        tk.Button(
            top,
            text="⚙ CONFIG",
            bg="#1E2430",
            fg=COLOR_TEXTO,
            activebackground="#2A3140",
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
            command=self._abrir_config,
        ).pack(side=tk.RIGHT)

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
        style.theme_use("default")
        style.configure(
            "Rham.Treeview",
            background=COLOR_PANEL,
            foreground=COLOR_TEXTO,
            fieldbackground=COLOR_PANEL,
            borderwidth=0,
            rowheight=26,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Rham.Treeview.Heading",
            background="#1C212B",
            foreground=COLOR_TEXTO,
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
        )
        style.map("Rham.Treeview", background=[("selected", "#273042")])

        cols = ("plugin", "fabricante", "categoria", "formato")
        self.tabla = ttk.Treeview(tabla_frame, columns=cols, show="headings", style="Rham.Treeview")
        self.tabla.heading("plugin", text="PLUGIN VST")
        self.tabla.heading("fabricante", text="FABRICANTE")
        self.tabla.heading("categoria", text="CATEGORÍA")
        self.tabla.heading("formato", text="FORMATO")

        self.tabla.column("plugin", width=260, anchor=tk.W)
        self.tabla.column("fabricante", width=170, anchor=tk.W)
        self.tabla.column("categoria", width=105, anchor=tk.CENTER)
        self.tabla.column("formato", width=85, anchor=tk.CENTER)

        scroll_y = ttk.Scrollbar(tabla_frame, orient=tk.VERTICAL, command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=scroll_y.set)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.tabla.pack(fill=tk.BOTH, expand=True)
        self.tabla.bind("<<TreeviewSelect>>", self._on_seleccion_tabla)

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
            fg=COLOR_DESCRIPCION,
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

        bottom = tk.Frame(self.root, bg=COLOR_FONDO, padx=12, pady=8)
        bottom.pack(fill=tk.X)

        tk.Checkbutton(
            bottom,
            text="SOLO-LOCAL",
            variable=self.var_solo_local,
            command=self._refrescar_tabla,
            bg=COLOR_FONDO,
            fg=COLOR_TEXTO,
            selectcolor=COLOR_PANEL,
            activebackground=COLOR_FONDO,
            activeforeground=COLOR_TEXTO,
            font=("Segoe UI", 8, "bold"),
        ).pack(side=tk.LEFT, padx=(0, 8))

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
        ).pack(side=tk.LEFT, padx=(0, 8))

        tk.Checkbutton(
            bottom,
            text="BYPASS RED",
            variable=self.var_bypass_red,
            bg=COLOR_FONDO,
            fg=COLOR_TEXTO,
            selectcolor=COLOR_PANEL,
            activebackground=COLOR_FONDO,
            activeforeground=COLOR_TEXTO,
            font=("Segoe UI", 8, "bold"),
        ).pack(side=tk.LEFT, padx=(0, 12))

        tk.Label(
            bottom,
            textvariable=self.var_estado,
            bg=COLOR_FONDO,
            fg=COLOR_MUTED,
            font=("Segoe UI", 9),
        ).pack(side=tk.RIGHT)

    def _refrescar_tabla(self):
        texto = self.var_busqueda.get().strip().lower()
        cat_filtro = self.var_cat_filtro.get()
        solo_fav = self.var_solo_fav.get()
        solo_local = self.var_solo_local.get()

        filtrados = []
        for p in self.plugins:
            if solo_fav and not p.get("favorito"):
                continue
            if solo_local and not p.get("ruta"):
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

        self.plugins_visibles = filtrados
        self.tabla.delete(*self.tabla.get_children())
        for idx, p in enumerate(filtrados):
            estrella = "★ " if p.get("favorito") else ""
            nombre_mostrar = f"{estrella}{p.get('nombre', '')}"
            self.tabla.insert(
                "",
                tk.END,
                iid=str(idx),
                values=(
                    nombre_mostrar,
                    p.get("fabricante", "Desconocido"),
                    p.get("categoria", "AUTO"),
                    p.get("formato", "VST3"),
                ),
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
        self.lbl_det_descripcion.config(text=desc)

        fmt = plugin.get("formato") or "VST3"
        arq = plugin.get("arquitectura") or "64-bit"
        self.lbl_det_meta.config(text=f"Formato: {fmt} · Arq: {arq}")

        self.var_categoria_det.set(plugin.get("categoria") or "AUTO")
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
        self.plugin_seleccionado["categoria"] = self.var_categoria_det.get()
        self._guardar_catalogo()
        self._refrescar_tabla()

    def _toggle_favorito(self):
        if not self.plugin_seleccionado:
            return
        self.plugin_seleccionado["favorito"] = not bool(self.plugin_seleccionado.get("favorito"))
        self._mostrar_inspector(self.plugin_seleccionado)
        self._guardar_catalogo()
        self._refrescar_tabla()

    def _escanear_carpeta(self):
        if self._ocupado:
            return
        carpeta = filedialog.askdirectory(title="Seleccionar carpeta de plugins VST")
        if not carpeta:
            return

        nuevos = 0
        for root_dir, _dirs, files in os.walk(carpeta):
            for fname in files:
                low = fname.lower()
                if low.endswith(".vst3") or low.endswith(".dll"):
                    ruta_full = os.path.join(root_dir, fname)
                    if ruta_full in self.ruta_a_plugin:
                        continue
                    nombre_base = os.path.splitext(fname)[0]
                    padre = os.path.basename(root_dir)
                    fabricante = (
                        padre
                        if padre and padre.lower() not in {"vst3", "plugins", "common files"}
                        else "Desconocido"
                    )
                    formato = "VST3" if low.endswith(".vst3") else "VST2"
                    item = {
                        "nombre": nombre_base,
                        "fabricante": fabricante,
                        "categoria": "AUTO",
                        "formato": formato,
                        "arquitectura": "64-bit",
                        "ruta": ruta_full,
                        "favorito": False,
                        "miniatura": "",
                        "descripcion": "",
                    }
                    item["descripcion"] = regla_local_descripcion(item)
                    self.plugins.append(item)
                    self.ruta_a_plugin[ruta_full] = item
                    nuevos += 1

        self._guardar_catalogo()
        self._refrescar_tabla()
        self.var_estado.set(f"Escaneo finalizado: {nuevos} plugin(s) nuevo(s) añadido(s).")

    def _sincronizar_descripciones_lotes(self):
        if self._ocupado:
            return
        if self.var_bypass_red.get():
            messagebox.showinfo(APP_TITULO, "BYPASS RED está activo; desactívalo para consultar la API de IA.")
            return

        api_key = self.config_ia.get("api_key_ia", "").strip()
        modelo = self.config_ia.get("modelo_ia", MODELO_IA_DEFECTO).strip() or MODELO_IA_DEFECTO
        if not api_key:
            messagebox.showwarning(
                APP_TITULO,
                "Configura primero tu API Key gratuita en ⚙ CONFIG para generar descripciones por lotes con IA.",
            )
            return

        pendientes = [
            p
            for p in self.plugins
            if not str(p.get("descripcion") or "").strip()
            or str(p.get("descripcion") or "").strip() == regla_local_descripcion(p)
            or str(p.get("descripcion") or "").strip() == FALLBACK_HONESTO
        ]
        if not pendientes:
            messagebox.showinfo(APP_TITULO, "Todos los plugins ya tienen descripción guardada en catálogo.")
            return

        self._ocupado = True

        def worker():
            total_lotes = (len(pendientes) + TAMANO_LOTE_IA - 1) // TAMANO_LOTE_IA
            actualizados = 0
            try:
                for idx_lote in range(total_lotes):
                    lote = pendientes[idx_lote * TAMANO_LOTE_IA : (idx_lote + 1) * TAMANO_LOTE_IA]
                    self.root.after(
                        0,
                        lambda a=idx_lote + 1, b=total_lotes: self.var_estado.set(
                            f"Consultando IA por lotes ({a}/{b})..."
                        ),
                    )
                    try:
                        res = describir_lote_gemini(lote, api_key=api_key, modelo=modelo, app_titulo=APP_TITULO)
                    except Exception as err:
                        self.root.after(
                            0,
                            lambda e=err, a=idx_lote + 1: self.var_estado.set(
                                f"Aviso en lote {a}: {e} (se mantiene caché previa)"
                            ),
                        )
                        continue

                    for p in lote:
                        clave = str(p.get("ruta") or p.get("nombre") or "")
                        if clave in res and res[clave]:
                            p["descripcion"] = res[clave]
                            actualizados += 1
                        elif not str(p.get("descripcion") or "").strip():
                            p["descripcion"] = FALLBACK_HONESTO

                    self.root.after(0, self._guardar_catalogo)
                    if idx_lote + 1 < total_lotes:
                        time.sleep(1.0)
            finally:
                def finalizar():
                    self._ocupado = False
                    self._guardar_catalogo()
                    self._refrescar_tabla()
                    if self.plugin_seleccionado:
                        self._mostrar_inspector(self.plugin_seleccionado)
                    self.var_estado.set(f"Descripciones actualizadas: {actualizados} plugin(s).")

                self.root.after(0, finalizar)

        threading.Thread(target=worker, daemon=True).start()

    def _sincronizar_miniaturas_auto(self):
        if self._ocupado:
            return
        if self.var_bypass_red.get():
            messagebox.showinfo(APP_TITULO, "BYPASS RED está activo; desactívalo para descargar miniaturas.")
            return
        if not PIL_DISPONIBLE:
            messagebox.showwarning(APP_TITULO, "Pillow (PIL) no está instalado para validar/guardar miniaturas.")
            return

        pendientes = [p for p in self.plugins if not str(p.get("miniatura") or "").strip()]
        if not pendientes:
            messagebox.showinfo(APP_TITULO, "No hay plugins pendientes de miniatura.")
            return

        self._ocupado = True

        def worker():
            encontradas = 0
            try:
                for i, p in enumerate(pendientes, start=1):
                    self.root.after(
                        0,
                        lambda cur=i, tot=len(pendientes), nom=p.get("nombre", ""): self.var_estado.set(
                            f"Buscando miniatura ({cur}/{tot}): {nom}"
                        ),
                    )
                    ruta_img = buscar_y_descargar_miniatura(p, self.miniaturas_dir, app_titulo=APP_TITULO)
                    if ruta_img:
                        p["miniatura"] = ruta_img
                        encontradas += 1
                    if i % 10 == 0:
                        self.root.after(0, self._guardar_catalogo)
            finally:
                def finalizar():
                    self._ocupado = False
                    self._guardar_catalogo()
                    if self.plugin_seleccionado:
                        self._mostrar_inspector(self.plugin_seleccionado)
                    self.var_estado.set(f"Miniaturas auto-cache: {encontradas} encontrada(s) de {len(pendientes)}.")

                self.root.after(0, finalizar)

        threading.Thread(target=worker, daemon=True).start()

    def _abrir_config(self):
        win = tk.Toplevel(self.root)
        win.title("Configuración IA · RHAM SCAN VST")
        win.geometry("440x210")
        win.configure(bg=COLOR_PANEL)
        win.transient(self.root)
        win.grab_set()

        tk.Label(
            win,
            text="API Key Gratuita de IA (se guarda localmente)",
            bg=COLOR_PANEL,
            fg=COLOR_ACENTO,
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor=tk.W, padx=16, pady=(14, 6))

        var_key = tk.StringVar(value=self.config_ia.get("api_key_ia", ""))
        tk.Entry(
            win,
            textvariable=var_key,
            show="*",
            bg="#101318",
            fg=COLOR_TEXTO,
            insertbackground=COLOR_TEXTO,
            relief=tk.FLAT,
            width=48,
        ).pack(padx=16, pady=(0, 10), ipady=4)

        tk.Label(
            win,
            text="Modelo Gemini:",
            bg=COLOR_PANEL,
            fg=COLOR_MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor=tk.W, padx=16)

        var_mod = tk.StringVar(value=self.config_ia.get("modelo_ia", MODELO_IA_DEFECTO))
        tk.Entry(
            win,
            textvariable=var_mod,
            bg="#101318",
            fg=COLOR_TEXTO,
            insertbackground=COLOR_TEXTO,
            relief=tk.FLAT,
            width=48,
        ).pack(padx=16, pady=(4, 14), ipady=4)

        def guardar():
            self.config_ia["api_key_ia"] = var_key.get().strip()
            self.config_ia["modelo_ia"] = var_mod.get().strip() or MODELO_IA_DEFECTO
            self._guardar_config_ia()
            self.var_estado.set("Configuración de IA guardada.")
            win.destroy()

        tk.Button(
            win,
            text="GUARDAR CONFIGURACIÓN",
            bg=COLOR_ACENTO,
            fg="#111111",
            relief=tk.FLAT,
            font=("Segoe UI", 9, "bold"),
            padx=12,
            pady=5,
            command=guardar,
        ).pack(anchor=tk.E, padx=16)


def main():
    root = tk.Tk()
    app = RhamScanVstApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
