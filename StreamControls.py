# client.py
import os
import sys
import time
import ctypes
from ctypes import wintypes
import tkinter as tk
from tkinter import simpledialog, messagebox
import socketio
import keyboard
import traceback

# ========================== Grund-Setup ==========================
SERVER_URL = "https://backend.streammallow.com"
APPFOLDER = os.path.join(os.getenv("APPDATA"), "StreamMallow")
TOKEN_FILE = os.path.join(APPFOLDER, "user_token.txt")

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
GetLastError = kernel32.GetLastError

# ========================== Token-Handling =======================
def get_user_token():
    os.makedirs(APPFOLDER, exist_ok=True)
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()
    root = tk.Tk(); root.withdraw()
    token = simpledialog.askstring("Token eingeben", "Bitte geben Sie Ihren Token ein:")
    if not token:
        try:
            messagebox.showwarning("Abbruch", "Kein Token eingegeben. Programm wird beendet.")
        except Exception:
            pass
        root.destroy(); raise SystemExit(1)
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(token)
    root.destroy()
    return token

# ========================== Keyboard-Block =======================
def block_letter(block_letter, block_duration):
    print(f"Blockiere den Buchstaben {block_letter} für {block_duration} Sekunden")
    keyboard.block_key(block_letter)
    try:
        time.sleep(block_duration)
    finally:
        keyboard.unblock_key(block_letter)
    print(f"Die Taste {block_letter} ist wieder freigegeben.")

# ========================== Maus-Invertierung ====================
POINT = wintypes.POINT
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

def get_pos():
    p = POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y

def set_pos(x, y):
    user32.SetCursorPos(int(x), int(y))

def invert_mouse(duration=5, speed_factor=1.0, sample_ms=8, margin=8, clamp=150):
    """
    Invertiert Mausbewegungen ohne 'Festkleben' am Rand:
    - Soft-Walls: Bewegung wird skaliert, sodass Ziel im Sichtbereich mit 'margin' bleibt.
    - Multi-Monitor: nutzt virtuelle Bildschirmkoordinaten.
    """
    vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    vh = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    left, top = vx, vy
    right, bottom = vx + vw - 1, vy + vh - 1

    delay = sample_ms / 1000.0
    end_time = time.time() + duration

    last_x, last_y = get_pos()
    print(f"Maus wird invertiert für {duration}s …")

    while time.time() < end_time:
        cur_x, cur_y = get_pos()
        u_dx = cur_x - last_x
        u_dy = cur_y - last_y
        if u_dx == 0 and u_dy == 0:
            time.sleep(delay)
            continue

        if clamp:
            u_dx = max(min(u_dx, clamp), -clamp)
            u_dy = max(min(u_dy, clamp), -clamp)

        move_x = -(1.0 + speed_factor) * u_dx
        move_y = -(1.0 + speed_factor) * u_dy

        # Soft-Walls
        scale = 1.0
        if move_x < 0:
            max_left = (cur_x - (left + margin))
            scale = 0.0 if max_left <= 0 else min(scale, max_left / (-move_x))
        elif move_x > 0:
            max_right = ((right - margin) - cur_x)
            scale = 0.0 if max_right <= 0 else min(scale, max_right / move_x)

        if move_y < 0:
            max_up = (cur_y - (top + margin))
            scale = 0.0 if max_up <= 0 else min(scale, max_up / (-move_y))
        elif move_y > 0:
            max_down = ((bottom - margin) - cur_y)
            scale = 0.0 if max_down <= 0 else min(scale, max_down / move_y)

        if scale != 1.0:
            move_x *= scale
            move_y *= scale

        new_x = cur_x + move_x
        new_y = cur_y + move_y

        new_x = max(left + margin, min(right - margin, int(round(new_x))))
        new_y = max(top + margin,  min(bottom - margin, int(round(new_y))))

        set_pos(new_x, new_y)
        last_x, last_y = new_x, new_y
        time.sleep(delay)

    print("Maus-Invertierung beendet.")

# ================== Screen-Rotation (WinAPI, primärer Screen) ====
# Konstanten
DMDO_DEFAULT = 0
DMDO_90     = 1
DMDO_180    = 2
DMDO_270    = 3
DM_DISPLAYORIENTATION = 0x00000080
DM_PELSWIDTH          = 0x00080000
DM_PELSHEIGHT         = 0x00100000
CDS_UPDATEREGISTRY    = 0x00000001
CDS_FULLSCREEN        = 0x00000004
DISP_CHANGE_SUCCESSFUL = 0

QDC_ONLY_ACTIVE_PATHS = 0x00000002
SDC_APPLY                 = 0x00000080
SDC_USE_SUPPLIED_DISPLAY_CONFIG = 0x00000020
SDC_SAVE_TO_DATABASE      = 0x00000200
SDC_ALLOW_CHANGES         = 0x00000004

DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME = 1
DISPLAYCONFIG_ROTATION_IDENTITY  = 0
DISPLAYCONFIG_ROTATION_ROTATE90  = 1
DISPLAYCONFIG_ROTATION_ROTATE180 = 2
DISPLAYCONFIG_ROTATION_ROTATE270 = 3

# Strukturen
class DEVMODE(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName",   ctypes.c_wchar * 32),
        ("dmSpecVersion",  ctypes.c_ushort),
        ("dmDriverVersion",ctypes.c_ushort),
        ("dmSize",         ctypes.c_ushort),
        ("dmDriverExtra",  ctypes.c_ushort),
        ("dmFields",       ctypes.c_ulong),
        ("dmOrientation",  ctypes.c_short),
        ("dmPaperSize",    ctypes.c_short),
        ("dmPaperLength",  ctypes.c_short),
        ("dmPaperWidth",   ctypes.c_short),
        ("dmScale",        ctypes.c_short),
        ("dmCopies",       ctypes.c_short),
        ("dmDefaultSource",ctypes.c_short),
        ("dmPrintQuality", ctypes.c_short),
        ("dmColor",        ctypes.c_short),
        ("dmDuplex",       ctypes.c_short),
        ("dmYResolution",  ctypes.c_short),
        ("dmTTOption",     ctypes.c_short),
        ("dmCollate",      ctypes.c_short),
        ("dmFormName",     ctypes.c_wchar * 32),
        ("dmLogPixels",    ctypes.c_ushort),
        ("dmBitsPerPel",   ctypes.c_ulong),
        ("dmPelsWidth",    ctypes.c_ulong),
        ("dmPelsHeight",   ctypes.c_ulong),
        ("dmDisplayFlags", ctypes.c_ulong),
        ("dmDisplayFrequency", ctypes.c_ulong),
        ("dmICMMethod",    ctypes.c_ulong),
        ("dmICMIntent",    ctypes.c_ulong),
        ("dmMediaType",    ctypes.c_ulong),
        ("dmDitherType",   ctypes.c_ulong),
        ("dmReserved1",    ctypes.c_ulong),
        ("dmReserved2",    ctypes.c_ulong),
        ("dmPanningWidth", ctypes.c_ulong),
        ("dmPanningHeight",ctypes.c_ulong),
        ("dmDisplayOrientation", ctypes.c_ulong),
    ]

class DISPLAY_DEVICE(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_uint32),
        ("DeviceName", ctypes.c_wchar * 32),
        ("DeviceString", ctypes.c_wchar * 128),
        ("StateFlags", ctypes.c_uint32),
        ("DeviceID", ctypes.c_wchar * 128),
        ("DeviceKey", ctypes.c_wchar * 128),
    ]

class LUID(ctypes.Structure):
    _fields_ = [("LowPart", ctypes.c_uint32),
                ("HighPart", ctypes.c_int32)]

class DISPLAYCONFIG_PATH_SOURCE_INFO(ctypes.Structure):
    _fields_ = [("adapterId", LUID),
                ("id", ctypes.c_uint32),
                ("modeInfoIdx", ctypes.c_uint32),
                ("statusFlags", ctypes.c_uint32)]

class DISPLAYCONFIG_PATH_TARGET_INFO(ctypes.Structure):
    _fields_ = [("adapterId", LUID),
                ("id", ctypes.c_uint32),
                ("modeInfoIdx", ctypes.c_uint32),
                ("outputTechnology", ctypes.c_uint32),
                ("rotation", ctypes.c_uint32),
                ("scaling", ctypes.c_uint32),
                ("refreshRate_Numerator", ctypes.c_uint32),
                ("refreshRate_Denominator", ctypes.c_uint32),
                ("scanLineOrdering", ctypes.c_uint32),
                ("targetAvailable", wintypes.BOOL),
                ("statusFlags", ctypes.c_uint32)]

class DISPLAYCONFIG_PATH_INFO(ctypes.Structure):
    _fields_ = [("sourceInfo", DISPLAYCONFIG_PATH_SOURCE_INFO),
                ("targetInfo", DISPLAYCONFIG_PATH_TARGET_INFO),
                ("flags", ctypes.c_uint32)]

DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE = 1

class POINTL(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long),
                ("y", ctypes.c_long)]

class DISPLAYCONFIG_SOURCE_MODE(ctypes.Structure):
    _fields_ = [("width", ctypes.c_uint32),
                ("height", ctypes.c_uint32),
                ("pixelFormat", ctypes.c_uint32),
                ("position", POINTL)]

class DISPLAYCONFIG_MODE_INFO_UNION(ctypes.Union):
    _fields_ = [("sourceMode", DISPLAYCONFIG_SOURCE_MODE)]

class DISPLAYCONFIG_MODE_INFO(ctypes.Structure):
    _fields_ = [("infoType", ctypes.c_uint32),
                ("id", ctypes.c_uint32),
                ("adapterId", LUID),
                ("u", DISPLAYCONFIG_MODE_INFO_UNION)]

class DISPLAYCONFIG_DEVICE_INFO_HEADER(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32),
                ("size", ctypes.c_uint32),
                ("adapterId", LUID),
                ("id", ctypes.c_uint32)]

class DISPLAYCONFIG_SOURCE_DEVICE_NAME(ctypes.Structure):
    _fields_ = [("header", DISPLAYCONFIG_DEVICE_INFO_HEADER),
                ("viewGdiDeviceName", ctypes.c_wchar * 32)]  # "\\.\DISPLAY2"

# --- KORREKTE SIGNATUREN FÜR WINAPI CALLS ---
EnumDisplayDevicesW = user32.EnumDisplayDevicesW
EnumDisplayDevicesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(DISPLAY_DEVICE), wintypes.DWORD]
EnumDisplayDevicesW.restype  = wintypes.BOOL

EnumDisplaySettingsW = user32.EnumDisplaySettingsW
EnumDisplaySettingsW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(DEVMODE)]
EnumDisplaySettingsW.restype  = wintypes.BOOL

ChangeDisplaySettingsExW = user32.ChangeDisplaySettingsExW
ChangeDisplaySettingsExW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(DEVMODE), wintypes.HWND, wintypes.DWORD, ctypes.c_void_p]
ChangeDisplaySettingsExW.restype  = wintypes.LONG

QueryDisplayConfig = user32.QueryDisplayConfig
QueryDisplayConfig.argtypes = [ctypes.c_uint32,
                               ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(DISPLAYCONFIG_PATH_INFO),
                               ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(DISPLAYCONFIG_MODE_INFO),
                               ctypes.c_void_p]
QueryDisplayConfig.restype = ctypes.c_long

SetDisplayConfig = user32.SetDisplayConfig
SetDisplayConfig.argtypes = [ctypes.c_uint32, ctypes.POINTER(DISPLAYCONFIG_PATH_INFO),
                             ctypes.c_uint32, ctypes.POINTER(DISPLAYCONFIG_MODE_INFO),
                             ctypes.c_uint32]
SetDisplayConfig.restype = ctypes.c_long

DisplayConfigGetDeviceInfo = user32.DisplayConfigGetDeviceInfo
DisplayConfigGetDeviceInfo.argtypes = [ctypes.c_void_p]
DisplayConfigGetDeviceInfo.restype = ctypes.c_long

GetDisplayConfigBufferSizes = user32.GetDisplayConfigBufferSizes
GetDisplayConfigBufferSizes.argtypes = [ctypes.c_uint32,
                                        ctypes.POINTER(ctypes.c_uint32),
                                        ctypes.POINTER(ctypes.c_uint32)]
GetDisplayConfigBufferSizes.restype = ctypes.c_long

ERROR_SUCCESS = 0

# Hilfsfunktionen (immer primäres Display)
def list_displays():
    out, i = [], 0
    while True:
        dd = DISPLAY_DEVICE(); dd.cb = ctypes.sizeof(DISPLAY_DEVICE)
        if not EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
            break
        out.append((dd.DeviceName, dd.DeviceString, dd.StateFlags))
        i += 1
    return out

def primary_display_name():
    # Primary-Flag 0x4
    for name, _, flags in list_displays():
        if flags & 0x4:
            return name
    return r"\\.\DISPLAY1"

DISP_CODES = {
    0: "DISP_CHANGE_SUCCESSFUL",
    1: "DISP_CHANGE_RESTART",
    -1: "DISP_CHANGE_FAILED",
    -2: "DISP_CHANGE_BADMODE",
    -3: "DISP_CHANGE_NOTUPDATED",
    -4: "DISP_CHANGE_BADFLAGS",
    -5: "DISP_CHANGE_BADPARAM",
    -6: "DISP_CHANGE_BADDUALVIEW",
}

def _apply(devname, dm, flags=(CDS_UPDATEREGISTRY | CDS_FULLSCREEN)):
    dev = ctypes.c_wchar_p(devname) if devname else None
    flags = int(flags)
    res = ChangeDisplaySettingsExW(dev, ctypes.byref(dm), None, flags, None)
    return int(res), DISP_CODES.get(int(res), f"UNKNOWN({int(res)})")

def _get_current(devname=None):
    dm = DEVMODE()
    dm.dmSize = ctypes.sizeof(DEVMODE)
    dev = ctypes.c_wchar_p(devname) if devname else None
    ok = EnumDisplaySettingsW(dev, -1, ctypes.byref(dm))  # ENUM_CURRENT_SETTINGS
    if not ok:
        raise RuntimeError(f"EnumDisplaySettingsW failed for {devname or 'PRIMARY'}")
    return dm

def _deg_to_dmdo(deg):
    deg = (deg % 360)
    return {0: DMDO_DEFAULT, 90: DMDO_90, 180: DMDO_180, 270: DMDO_270}[deg]

def _query_paths_modes():
    num_paths = ctypes.c_uint32(0)
    num_modes = ctypes.c_uint32(0)
    ret = GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(num_paths), ctypes.byref(num_modes))
    if ret != ERROR_SUCCESS:
        raise RuntimeError(f"GetDisplayConfigBufferSizes failed: {ret}")
    paths = (DISPLAYCONFIG_PATH_INFO * num_paths.value)()
    modes = (DISPLAYCONFIG_MODE_INFO * num_modes.value)()
    ret = QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(num_paths), paths,
                             ctypes.byref(num_modes), modes, None)
    if ret != ERROR_SUCCESS:
        raise RuntimeError(f"QueryDisplayConfig(data) failed: {ret}")
    return paths, num_paths.value, modes, num_modes.value

def _source_name_for(adapterId, sourceId):
    info = DISPLAYCONFIG_SOURCE_DEVICE_NAME()
    info.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME
    info.header.size = ctypes.sizeof(DISPLAYCONFIG_SOURCE_DEVICE_NAME)
    info.header.adapterId = adapterId
    info.header.id = sourceId
    ret = DisplayConfigGetDeviceInfo(ctypes.byref(info))
    if ret != ERROR_SUCCESS:
        return None
    return info.viewGdiDeviceName

def _rotation_to_dc(deg):
    deg = (deg % 360)
    return {
        0: DISPLAYCONFIG_ROTATION_IDENTITY,
        90: DISPLAYCONFIG_ROTATION_ROTATE90,
        180: DISPLAYCONFIG_ROTATION_ROTATE180,
        270: DISPLAYCONFIG_ROTATION_ROTATE270
    }[deg]

def rotate_with_setdisplayconfig(degrees=90):
    """Rotation über SetDisplayConfig – IMMER primärer Screen."""
    devname = primary_display_name()
    paths, n_paths, modes, n_modes = _query_paths_modes()
    target_rot = _rotation_to_dc(degrees)
    changed = False

    for i in range(n_paths):
        p = paths[i]
        src = p.sourceInfo
        name = _source_name_for(src.adapterId, src.id)
        if not name:
            continue
        if name == devname:
            p.targetInfo.rotation = target_rot
            paths[i] = p
            changed = True
            break

    if not changed:
        print(f"SetDisplayConfig: Kein aktiver Pfad für {devname} gefunden.")
        return False

    for flags in (SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_APPLY | SDC_SAVE_TO_DATABASE,
                  SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_APPLY):
        ret = SetDisplayConfig(n_paths, paths, n_modes, modes, flags)
        if ret == ERROR_SUCCESS:
            return True
    print("SetDisplayConfig schlug fehl.")
    return False

# --- High-Level: temporäre Rotation mit Fallback & Restore (primär) ---
def rotate_temporarily(duration_seconds=5, degrees=90):
    r"""
    Dreht den **primären** Bildschirm temporär.
    1) Versuch via ChangeDisplaySettingsExW (mit Strategien)
    2) Fallback via SetDisplayConfig, wenn BADMODE/FAILED
    """
    devname = primary_display_name()

    try:
        # 1) ChangeDisplaySettingsExW – Strategien durchprobieren
        orig = _get_current(devname)
        orig_orient = int(orig.dmDisplayOrientation)
        orig_w, orig_h = int(orig.dmPelsWidth), int(orig.dmPelsHeight)
        new_orient = _deg_to_dmdo(degrees)

        if new_orient == orig_orient:
            print("Zielorientierung entspricht bereits dem aktuellen Zustand.")
            time.sleep(duration_seconds)
            return True

        strategies = [
            ( (orig_orient % 2) != (new_orient % 2),  CDS_UPDATEREGISTRY | CDS_FULLSCREEN ),
            ( (orig_orient % 2) != (new_orient % 2),  0 ),
            ( False,                                   CDS_UPDATEREGISTRY | CDS_FULLSCREEN ),
            ( False,                                   0 ),
        ]
        applied = None
        for do_swap, flags in strategies:
            dm = _get_current(devname)
            dm.dmSize = ctypes.sizeof(DEVMODE)
            dm.dmFields = DM_DISPLAYORIENTATION
            dm.dmDisplayOrientation = new_orient
            if do_swap:
                dm.dmFields |= DM_PELSWIDTH | DM_PELSHEIGHT
                dm.dmPelsWidth, dm.dmPelsHeight = dm.dmPelsHeight, dm.dmPelsWidth
            res, txt = _apply(devname, dm, flags)
            print(f"Try rotate {devname}: swap={do_swap}, flags=0x{int(flags):08X} -> {txt}")
            if res == DISP_CHANGE_SUCCESSFUL:
                applied = (do_swap, flags, orig_orient, orig_w, orig_h)
                break
            else:
                print(f"GetLastError={GetLastError()}")

        if applied:
            try:
                print(f"Bildschirm {devname} gedreht: {degrees}° für {duration_seconds}s …")
                time.sleep(duration_seconds)
            finally:
                do_swap, flags_used, oo, ow, oh = applied
                dm_back = _get_current(devname)
                dm_back.dmSize = ctypes.sizeof(DEVMODE)
                dm_back.dmFields = DM_DISPLAYORIENTATION
                dm_back.dmDisplayOrientation = oo
                if do_swap:
                    dm_back.dmFields |= DM_PELSWIDTH | DM_PELSHEIGHT
                    dm_back.dmPelsWidth = ow
                    dm_back.dmPelsHeight = oh
                for flags_back in (flags_used, 0, CDS_UPDATEREGISTRY | CDS_FULLSCREEN):
                    res2, txt2 = _apply(devname, dm_back, flags_back)
                    print(f"Restore {devname} flags=0x{int(flags_back):08X} -> {txt2}")
                    if res2 == DISP_CHANGE_SUCCESSFUL:
                        print("Zurückgedreht.")
                        return True
                print(f"Zurückdrehen fehlgeschlagen! (GetLastError={GetLastError()})")
                return False

        # 2) Fallback: SetDisplayConfig
        print("Wechsle auf SetDisplayConfig-Fallback …")
        if not rotate_with_setdisplayconfig(degrees):
            print("SetDisplayConfig: Rotation fehlgeschlagen.")
            return False

        try:
            print(f"Bildschirm {devname} (SDC) gedreht: {degrees}° für {duration_seconds}s …")
            time.sleep(duration_seconds)
        finally:
            if not rotate_with_setdisplayconfig(0):
                print("SetDisplayConfig: Zurückdrehen fehlgeschlagen.")
                return False
            print("Zurückgedreht (SDC).")
            return True

    except Exception as e:
        print("rotate_temporarily Exception:", e)
        traceback.print_exc()
        return False

def to_int(val, default=None):
    try:
        return int(round(float(val)))
    except Exception:
        return default

def to_float(val, default=None):
    try:
        return float(val)
    except Exception:
        return default

# ========================== Socket.IO Client ======================
token = get_user_token()
sio = socketio.Client(reconnection=True, reconnection_attempts=0, reconnection_delay=1)

@sio.event
def connect():
    print("Verbunden, SID:", sio.sid)
    sio.emit("registerControl", token)
    try:
        print("Gefundene Displays:", [d[0] for d in list_displays()])
    except Exception as e:
        print("Display-List fehlgeschlagen:", e)

@sio.on("newMessage")
def on_new_message(data):
    print("newMessage empfangen:", data)

@sio.on("blockLetter")
def on_new_blockLetter(data):
    letter = data.get("letter")
    duration = data.get("duration")
    print("blockLetter empfangen:", letter, duration)
    block_letter(letter, duration)

@sio.on("invertMouse")
def on_new_invertMouse(duration):
    print("invertMouse empfangen sec", duration)
    invert_mouse(duration)

@sio.on("rotateScreen")
def on_new_rotateScreen(data):
    duration = to_float(data.get("duration"), 5.0)
    degrees  = to_int(data.get("degrees"), 0)
    print("rotateScreen empfangen:", duration, degrees)
    rotate_temporarily(duration_seconds=duration, degrees=degrees)

@sio.on("controlRegistered")
def on_control_registered():
    print("Verbindung hergestellt. Steuerung ist nun bereit.")
    try:
        messagebox.showinfo("Verbunden", "Die Verbindung zum Server wurde hergestellt. Die Steuerung ist nun bereit.")
    except Exception:
        pass

@sio.on("tokenNotFound")
def on_token_not_found():
    if os.path.exists(TOKEN_FILE):
        os.remove(TOKEN_FILE)
    print("Token ungültig. Bitte Programm neu starten und gültigen Token eingeben.")
    try:
        messagebox.showerror("Token ungültig", "Ihr Token wurde nicht gefunden oder ist ungültig. Das Programm wird beendet.")
    except Exception:
        pass
    os.execl(sys.executable, sys.executable, *sys.argv)

@sio.event
def disconnect():
    print("Getrennt")
    try:
        messagebox.showwarning("Verbindung getrennt", "Die Verbindung zum Server wurde unterbrochen. Das Programm wird neu gestartet.")
    except Exception:
        pass
    os.execl(sys.executable, sys.executable, *sys.argv)

# ========================== Start ================================
if __name__ == "__main__":
    # Falls dein Server nur WebSocket will:
    # sio.connect(SERVER_URL, transports=["websocket"])
    sio.connect(SERVER_URL)
    sio.wait()
