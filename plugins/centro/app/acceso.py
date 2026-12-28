"""Acceso directo al tablero en el escritorio (Windows, macOS y Linux).

- La primera vez que se abre el tablero crea "Centro Claude Code" en el escritorio. Si la persona lo borra,
  no se vuelve a crear solo (queda anotado en acceso.json); `servidor.py --acceso` lo crea de nuevo.
- El acceso directo no apunta al servidor sino a un lanzador fijo en la carpeta de datos (abrir.pyw / abrir.py).
  Así sobrevive a las actualizaciones del plugin, que cambian de carpeta: cada vez que corre el tablero o el
  aviso del plugin, el lanzador se reescribe con la ruta actual.
- Ícono: el de la app de escritorio de Claude si está instalada en la PC (se arma en el momento, no viaja en
  el repo); si no, uno propio dibujado acá.
- CENTRO_ACCESO=0 lo apaga. CENTRO_ESCRITORIO cambia la carpeta del escritorio (pruebas).
Nunca falla hacia afuera: ante un error lo anota en acceso.json y sigue.
"""
import glob, json, os, shutil, struct, subprocess, sys, time, zlib
from pathlib import Path

NOMBRE = "Centro Claude Code"
SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _estado_f(datos):
    return Path(datos) / "acceso.json"


def leer(datos):
    try:
        e = json.loads(_estado_f(datos).read_text("utf-8"))
        return e if isinstance(e, dict) else {}
    except Exception:
        return {}


def _guardar(datos, est):
    f = _estado_f(datos)
    tmp = f.with_name(f"acceso.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(est, ensure_ascii=False), "utf-8")
    os.replace(tmp, f)


def apagado():
    return os.environ.get("CENTRO_ACCESO", "").strip() == "0"


def escritorio():
    """Dónde va el acceso directo: el escritorio, o None si no hay.
    En macOS va a ~/Applications (Launchpad y Spotlight): el escritorio está protegido y escribir ahí
    le haría aparecer a la persona un pedido de permiso que no pidió."""
    if os.environ.get("CENTRO_ESCRITORIO"):
        return Path(os.environ["CENTRO_ESCRITORIO"])
    if sys.platform == "darwin":
        d = Path.home() / "Applications"
        d.mkdir(exist_ok=True)
        return d
    if os.name == "nt":  # respeta el escritorio movido a OneDrive
        try:
            import ctypes
            from ctypes import wintypes
            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buf) == 0 and buf.value:
                return Path(buf.value)
        except Exception:
            pass
    elif sys.platform.startswith("linux"):
        try:
            r = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=5)
            d = Path(r.stdout.strip())
            if r.returncode == 0 and d.is_dir() and d != Path.home():
                return d
        except Exception:
            pass
    d = Path.home() / "Desktop"
    return d if d.is_dir() else None


def python_ventana():
    """(ejecutable, argumentos previos) para abrir el lanzador. En Windows, el lanzador pyw -3 (sin consola,
    sobrevive a cambiar de versión de Python) o si no hay, el pythonw de este Python."""
    exe = Path(sys.executable)
    if os.name == "nt":
        pyw = shutil.which("pyw")
        if pyw:
            return Path(pyw), ["-3"]
        w = exe.with_name("pythonw.exe")
        if w.exists():
            return w, []
    return exe, []


# ---------- lanzador fijo en la carpeta de datos ----------
LANZADOR = '''# Lanzador del Centro de Claude Code: lo usa el acceso directo del escritorio. Se reescribe solo.
import os, runpy, sys
SERVIDOR = {servidor!r}
DATOS = {datos!r}
if not os.path.exists(SERVIDOR):
    MSJ = ("No encuentro el Centro en " + SERVIDOR + ". Si se actualizó o se movió, abrí Claude Code una vez "
           "(o corré abrir.cmd / abrir.sh del repo) y el acceso directo se arregla solo.")
    if os.name == "nt" and not os.environ.get("CENTRO_ESCRITORIO"):
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, MSJ, "Centro Claude Code", 0x30)
    else:
        print(MSJ, file=sys.stderr)
    sys.exit(1)
sys.argv = [SERVIDOR, "--datos", DATOS]
sys.path.insert(0, os.path.dirname(SERVIDOR))
runpy.run_path(SERVIDOR, run_name="__main__")
'''


def lanzador(datos):
    return Path(datos) / ("abrir.pyw" if os.name == "nt" else "abrir.py")


def escribir_lanzador(datos, servidor):
    """Escribe el lanzador si cambió. Devuelve su ruta."""
    f = lanzador(datos)
    texto = LANZADOR.format(servidor=str(Path(servidor).resolve()), datos=str(Path(datos).resolve()))
    try:
        if f.read_text("utf-8") == texto:
            return f
    except Exception:
        pass
    tmp = f.with_name(f"{f.name}.{os.getpid()}.tmp")
    tmp.write_text(texto, "utf-8")
    os.replace(tmp, f)
    return f


# ---------- íconos ----------
def _png(ancho, filas):
    def bloque(tipo, data):
        return struct.pack(">I", len(data)) + tipo + data + struct.pack(">I", zlib.crc32(tipo + data) & 0xFFFFFFFF)
    crudo = b"".join(b"\x00" + bytes(f) for f in filas)
    return (b"\x89PNG\r\n\x1a\n" + bloque(b"IHDR", struct.pack(">IIBBBBB", ancho, len(filas), 8, 6, 0, 0, 0))
            + bloque(b"IDAT", zlib.compress(crudo, 9)) + bloque(b"IEND", b""))


def png_propio(t):
    """Ícono propio: cuadrado redondeado terracota con un medidor blanco (el puntaje). Con suavizado."""
    fondo, blanco = (217, 119, 87), (255, 255, 255)
    r_esq, s = t * 0.22, 3  # radio de las esquinas, submuestras por lado
    filas = []
    for y in range(t):
        fila = bytearray()
        for x in range(t):
            cub = blan = 0
            for sy in range(s):
                for sx in range(s):
                    px, py = x + (sx + .5) / s, y + (sy + .5) / s
                    dx = max(r_esq - px, px - (t - r_esq), 0)
                    dy = max(r_esq - py, py - (t - r_esq), 0)
                    if dx * dx + dy * dy > r_esq * r_esq:
                        continue
                    cub += 1
                    cx, cy = px - t / 2, py - t * 0.56
                    d = (cx * cx + cy * cy) ** .5
                    if t * 0.26 <= d <= t * 0.36 and cy <= t * 0.08:  # arco del medidor
                        blan += 1
                    elif 0 <= (cx - cy) * 0.7071 <= t * 0.22 and abs(cx + cy) * 0.7071 <= t * 0.032:
                        blan += 1  # aguja, apuntando arriba a la derecha
                    elif d <= t * 0.07:
                        blan += 1  # eje
            n = s * s
            a = round(255 * cub / n)
            if cub:
                k = blan / cub
                fila += bytes(round(fondo[i] * (1 - k) + blanco[i] * k) for i in range(3)) + bytes([a])
            else:
                fila += b"\x00\x00\x00\x00"
        filas.append(fila)
    return _png(t, filas)


def _carpetas_claude_msix():
    """Dónde está instalada la app de escritorio de Claude (paquete MSIX). WindowsApps no deja listar, así que se pregunta."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "Get-AppxPackage -Name Claude | ForEach-Object { $_.InstallLocation }"],
                           capture_output=True, timeout=20, creationflags=SIN_VENTANA)
        return [l.strip() for l in r.stdout.decode("utf-8", "replace").splitlines() if l.strip()]
    except Exception:
        return []


def _pngs_de_claude():
    """PNG por tamaño sacados de la app de escritorio de Claude instalada en la PC."""
    for raiz in _carpetas_claude_msix():
        out = {}
        for t in (16, 24, 32, 48, 256):
            f = Path(raiz) / "assets" / f"Square44x44Logo.targetsize-{t}_altform-unplated.png"
            try:
                b = f.read_bytes()
                if b.startswith(b"\x89PNG"):
                    out[t] = b
            except Exception:
                pass
        if 256 in out or 48 in out:
            return out
    return {}


def ico(pngs):
    """Arma un .ico con PNG adentro (Windows Vista o más nuevo)."""
    tams = sorted(pngs)
    cab = struct.pack("<HHH", 0, 1, len(tams))
    off, ent, cuerpo = 6 + 16 * len(tams), b"", b""
    for t in tams:
        b = pngs[t]
        ent += struct.pack("<BBBBHHII", t % 256, t % 256, 0, 0, 1, 32, len(b), off + len(cuerpo))
        cuerpo += b
    return cab + ent + cuerpo


def icns(png256):
    """Un .icns mínimo (macOS 10.7+) con el PNG de 256 adentro."""
    elem = b"ic08" + struct.pack(">I", 8 + len(png256)) + png256
    return b"icns" + struct.pack(">I", 8 + len(elem)) + elem


def _icns_de_claude():
    for f in sorted(glob.glob("/Applications/Claude.app/Contents/Resources/*.icns"), key=lambda p: -os.path.getsize(p)):
        return f
    return None


def armar_icono(datos):
    """Deja el ícono en la carpeta de datos y devuelve (ruta, de_donde)."""
    datos = Path(datos)
    if os.name == "nt":
        pngs, de = _pngs_de_claude(), "claude"
        if not pngs:
            pngs, de = {t: png_propio(t) for t in (16, 32, 48, 256)}, "propio"
        f = datos / "centro.ico"
        f.write_bytes(ico(pngs))
        return f, de
    if sys.platform == "darwin":
        f = datos / "centro.icns"
        c = _icns_de_claude()
        if c:
            shutil.copyfile(c, f)
            return f, "claude"
        f.write_bytes(icns(png_propio(256)))
        return f, "propio"
    f = datos / "centro.png"
    f.write_bytes(png_propio(256))
    return f, "propio"


# ---------- acceso directo por sistema ----------
PS_LNK = ("$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut($env:C_LNK); $s.TargetPath=$env:C_EXE; "
          "$s.Arguments=$env:C_ARGS; $s.WorkingDirectory=$env:C_DIR; $s.IconLocation=$env:C_ICO+',0'; "
          "$s.Description='Abre el tablero del Centro de Claude Code'; $s.Save()")


def _windows(dest, py, lanz, icono, previos=()):
    f = dest / f"{NOMBRE}.lnk"
    env = {**os.environ, "C_LNK": str(f), "C_EXE": str(py), "C_ARGS": " ".join([*previos, f'"{lanz}"']), "C_DIR": str(lanz.parent), "C_ICO": str(icono)}
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PS_LNK], env=env,
                       capture_output=True, timeout=30, creationflags=SIN_VENTANA)
    if r.returncode or not f.exists():
        raise RuntimeError("no pude crear el .lnk: " + r.stderr.decode("utf-8", "replace").strip()[-300:])
    return [f]


def _mac(dest, py, lanz, icono, previos=()):
    import shlex
    app = dest / f"{NOMBRE}.app"
    mac = app / "Contents" / "MacOS"
    res = app / "Contents" / "Resources"
    mac.mkdir(parents=True, exist_ok=True)
    res.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(icono, res / "centro.icns")
    (app / "Contents" / "Info.plist").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><dict>\n'
        f'<key>CFBundleName</key><string>{NOMBRE}</string>\n<key>CFBundleExecutable</key><string>centro</string>\n'
        '<key>CFBundleIdentifier</key><string>io.github.centro-claude</string>\n'
        '<key>CFBundleIconFile</key><string>centro</string>\n<key>CFBundlePackageType</key><string>APPL</string>\n'
        '<key>LSUIElement</key><true/>\n</dict></plist>\n', "utf-8")
    sh = mac / "centro"
    # En segundo plano y termina: macOS no relanza una app que sigue abierta, y el servidor vive horas.
    # Si el Python guardado ya no está (Homebrew cambió de versión), prueba los python3 de siempre.
    candidatos = " ".join(shlex.quote(c) for c in (str(py), "/opt/homebrew/bin/python3", "/usr/local/bin/python3", "/usr/bin/python3"))
    sh.write_text("#!/bin/sh\n"
                  f"for p in {candidatos}; do\n"
                  f'  if [ -x "$p" ]; then nohup "$p" {shlex.quote(str(lanz))} >/dev/null 2>&1 & exit 0; fi\n'
                  "done\nexit 1\n", "utf-8")
    sh.chmod(0o755)
    return [app]


def _desktop_exec(s):
    """Un argumento entre comillas según la especificación de los .desktop."""
    s = s.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
    s = '"' + s.replace("%", "%%") + '"'
    return s.replace("\\", "\\\\")  # la regla de escape de los strings se aplica antes que la de comillas: va doble


def _linux(dest, py, lanz, icono, previos=()):
    texto = ("[Desktop Entry]\nType=Application\nVersion=1.0\n"
             f"Name={NOMBRE}\nComment=Abre el tablero del Centro de Claude Code\n"
             f"Exec={_desktop_exec(str(py))} {_desktop_exec(str(lanz))}\nIcon={icono}\nTerminal=false\nCategories=Development;\n")
    hechos = []
    menu = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "applications"
    for d in ([dest] if dest else []) + ([] if os.environ.get("CENTRO_ESCRITORIO") else [menu]):
        d.mkdir(parents=True, exist_ok=True)
        f = d / "centro-claude.desktop"
        f.write_text(texto, "utf-8")
        f.chmod(0o755)
        hechos.append(f)
        if d == dest and shutil.which("gio"):  # GNOME pide marcarlo como confiable para abrirlo con doble clic
            subprocess.run(["gio", "set", str(f), "metadata::trusted", "true"], capture_output=True, timeout=5)
    return hechos


def crear(datos, servidor, forzar=False):
    """Crea el acceso directo si corresponde. Devuelve el estado guardado en acceso.json."""
    datos = Path(datos)
    est = leer(datos)
    if apagado() and not forzar:
        return est
    try:
        datos.mkdir(parents=True, exist_ok=True)
        lanz = escribir_lanzador(datos, servidor)
        if est.get("hecho") and not forzar:
            return est  # ya se creó una vez: si lo borraron, se respeta
        dest = escritorio()
        if not dest and not sys.platform.startswith("linux"):
            est.update(hecho=True, rutas=[], error="no encontré la carpeta del escritorio", fecha=time.strftime("%Y-%m-%d %H:%M"))
            _guardar(datos, est)
            return est
        previo = dest / (f"{NOMBRE}.lnk" if os.name == "nt" else f"{NOMBRE}.app" if sys.platform == "darwin" else "centro-claude.desktop") if dest else None
        if previo and previo.exists() and not forzar and not est.get("rutas") and est.get("en_curso") != str(previo):
            est.update(hecho=True, rutas=[], ya_habia=str(previo), error="", fecha=time.strftime("%Y-%m-%d %H:%M"))
            _guardar(datos, est)  # ya había uno con ese nombre (hecho a mano u otra instalación): no lo piso
            return est
        if previo:  # si el proceso se corta a mitad, la próxima vez lo reconoce como propio y lo termina
            est["en_curso"] = str(previo)
            _guardar(datos, est)
        icono, de = armar_icono(datos)
        py, previos = python_ventana()
        hacer = _windows if os.name == "nt" else _mac if sys.platform == "darwin" else _linux
        rutas = hacer(dest, py, lanz, icono, previos)
        est = {"hecho": True, "rutas": [str(r) for r in rutas], "icono": de, "python": str(py), "error": "",
               "fecha": time.strftime("%Y-%m-%d %H:%M")}
    except Exception as e:  # reintenta en las próximas aperturas; a la tercera falla deja de intentar solo
        fallos = int(est.get("fallos") or 0) + 1
        est.update(hecho=fallos >= 3, fallos=fallos, error=str(e)[:300], fecha=time.strftime("%Y-%m-%d %H:%M"))
    try:
        _guardar(datos, est)
    except Exception:
        pass
    return est


def refrescar(datos, servidor):
    """Para el aviso del plugin: si el acceso directo existe, deja el lanzador apuntando a esta versión.
    Si el Python que abre el acceso ya no existe (se actualizó o se borró), lo rehace con el actual."""
    try:
        est = leer(datos)
        if not est.get("rutas"):
            return
        escribir_lanzador(datos, servidor)
        vivos = [r for r in est["rutas"] if Path(r).exists()]
        if vivos and est.get("python") and not Path(est["python"]).exists():
            crear(datos, servidor, forzar=True)
    except Exception:
        pass
