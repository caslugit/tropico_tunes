"""Inicializador desktop autossuficiente do TRÓPICO.

Este módulo é empacotado como um executável sem console. Ele prepara o banco
local, inicia o Flask apenas no computador do usuário e abre a loja no navegador.
"""

from __future__ import annotations

import ctypes
import os
import secrets
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path


APP_NAME = "Trópico Tunes"
HOST = "127.0.0.1"
PORT_RANGE = range(5057, 5070)
MUTEX_NAME = "Local\\TropicoTunesDesktopApp"


def data_directory() -> Path:
    """Retorna a pasta persistente e gravável usada pela instalação atual."""
    if os.name == "nt":
        base = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "TropicoTunes"


def prepare_environment(data_dir: Path) -> None:
    """Configura banco e chave secreta antes de importar a aplicação Flask."""
    instance_dir = data_dir / "data"
    instance_dir.mkdir(parents=True, exist_ok=True)

    secret_file = data_dir / "secret.key"
    if secret_file.exists():
        secret_key = secret_file.read_text(encoding="utf-8").strip()
    else:
        secret_key = secrets.token_urlsafe(48)
        secret_file.write_text(secret_key, encoding="utf-8")

    os.environ["TROPICO_INSTANCE_PATH"] = str(instance_dir.resolve())
    os.environ["DATABASE_URL"] = "sqlite:///tropico.db"
    os.environ["SECRET_KEY"] = secret_key
    os.environ["SESSION_COOKIE_SECURE"] = "false"


def acquire_windows_mutex():
    """Evita dois servidores usando o mesmo banco ao mesmo tempo no Windows."""
    if os.name != "nt":
        return None, True

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    already_running = ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
    return handle, not already_running


def read_running_url(data_dir: Path, timeout: float = 5.0) -> str | None:
    port_file = data_dir / "server.port"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            port = int(port_file.read_text(encoding="ascii").strip())
            with socket.create_connection((HOST, port), timeout=0.4):
                return f"http://{HOST}:{port}/"
        except (OSError, ValueError):
            time.sleep(0.2)
    return None


def create_server(app):
    """Encontra uma porta local livre e cria um servidor encerrável."""
    from werkzeug.serving import make_server

    last_error = None
    for port in PORT_RANGE:
        try:
            return make_server(HOST, port, app, threaded=True), port
        except OSError as error:
            last_error = error
    raise RuntimeError("Nenhuma porta local está disponível para o TRÓPICO.") from last_error


def build_application(data_dir: Path):
    """Cria o app e sincroniza o banco sem apagar dados existentes."""
    prepare_environment(data_dir)

    # A importação precisa acontecer depois das variáveis acima.
    from app import create_app

    app = create_app()
    result = app.test_cli_runner().invoke(args=["seed"])
    if result.exception:
        raise RuntimeError("Não foi possível preparar o banco local.") from result.exception
    return app


class DesktopWindow:
    """Janela Win32 nativa, sem dependências gráficas adicionais."""

    BUTTON_OPEN = 1001
    BUTTON_STOP = 1002

    def __init__(self, server, url: str, port_file: Path):
        self.server = server
        self.url = url
        self.port_file = port_file
        self.stopping = False
        self.hwnd = None
        self._window_proc = None
        self._background_brush = None
        self._fonts = []

    def open_browser(self):
        if os.getenv("TROPICO_SKIP_BROWSER") == "1":
            return
        webbrowser.open(self.url, new=2)

    def stop(self):
        if self.stopping:
            return
        self.stopping = True
        self.port_file.unlink(missing_ok=True)
        threading.Thread(target=self.server.shutdown, daemon=True).start()
        if self.hwnd:
            ctypes.windll.user32.DestroyWindow(self.hwnd)

    def _create_font(self, size: int, weight: int = 400):
        font = ctypes.windll.gdi32.CreateFontW(
            -size,
            0,
            0,
            0,
            weight,
            0,
            0,
            0,
            1,
            0,
            0,
            5,
            0,
            "Segoe UI",
        )
        self._fonts.append(font)
        return font

    def _add_control(self, class_name, text, style, x, y, width, height, control_id, font):
        user32 = ctypes.windll.user32
        handle = user32.CreateWindowExW(
            0,
            class_name,
            text,
            style | 0x40000000,  # WS_CHILD
            x,
            y,
            width,
            height,
            self.hwnd,
            control_id,
            None,
            None,
        )
        user32.SendMessageW(handle, 0x0030, font, True)  # WM_SETFONT
        user32.ShowWindow(handle, 5)
        return handle

    def run(self):
        if os.name != "nt":
            self.open_browser()
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                self.stop()
            return

        from ctypes import wintypes

        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        kernel32 = ctypes.windll.kernel32

        WM_DESTROY = 0x0002
        WM_CLOSE = 0x0010
        WM_COMMAND = 0x0111
        WM_CTLCOLORSTATIC = 0x0138
        WM_CTLCOLORBTN = 0x0135
        WS_VISIBLE = 0x10000000
        WS_TABSTOP = 0x00010000
        BS_PUSHBUTTON = 0x00000000
        SS_LEFT = 0x00000000

        WNDPROC = ctypes.WINFUNCTYPE(
            wintypes.LPARAM,
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        )

        class WNDCLASSEXW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("style", wintypes.UINT),
                ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR),
                ("hIconSm", wintypes.HICON),
            ]

        background_color = 0x001C2317  # COLORREF: #17231c
        text_color = 0x00E3EEF4  # COLORREF: #f4eee3
        self._background_brush = gdi32.CreateSolidBrush(background_color)

        def window_proc(hwnd, message, wparam, lparam):
            if message == WM_COMMAND:
                command_id = wparam & 0xFFFF
                if command_id == self.BUTTON_OPEN:
                    self.open_browser()
                    return 0
                if command_id == self.BUTTON_STOP:
                    self.stop()
                    return 0
            elif message == WM_CLOSE:
                self.stop()
                return 0
            elif message in (WM_CTLCOLORSTATIC, WM_CTLCOLORBTN):
                gdi32.SetTextColor(wparam, text_color)
                gdi32.SetBkColor(wparam, background_color)
                return self._background_brush
            elif message == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, message, wparam, lparam)

        self._window_proc = WNDPROC(window_proc)
        class_name = "TropicoTunesDesktopWindow"
        instance = kernel32.GetModuleHandleW(None)
        window_class = WNDCLASSEXW()
        window_class.cbSize = ctypes.sizeof(WNDCLASSEXW)
        window_class.lpfnWndProc = self._window_proc
        window_class.hInstance = instance
        window_class.hCursor = user32.LoadCursorW(None, 32512)
        window_class.hbrBackground = self._background_brush
        window_class.lpszClassName = class_name
        user32.RegisterClassExW(ctypes.byref(window_class))

        width, height = 500, 285
        x = max(0, (user32.GetSystemMetrics(0) - width) // 2)
        y = max(0, (user32.GetSystemMetrics(1) - height) // 2)
        window_style = 0x00C80000  # WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX
        self.hwnd = user32.CreateWindowExW(
            0,
            class_name,
            APP_NAME,
            window_style,
            x,
            y,
            width,
            height,
            None,
            None,
            instance,
            None,
        )
        if not self.hwnd:
            raise RuntimeError("Não foi possível criar a janela do aplicativo.")

        title_font = self._create_font(34, 700)
        body_font = self._create_font(18, 400)
        small_font = self._create_font(15, 400)
        button_font = self._create_font(16, 600)
        self._add_control("STATIC", "TRÓPICO  ●", SS_LEFT, 28, 22, 420, 48, 0, title_font)
        self._add_control(
            "STATIC",
            "A loja está rodando neste computador.",
            SS_LEFT,
            30,
            79,
            420,
            28,
            0,
            body_font,
        )
        self._add_control(
            "STATIC",
            "Você pode minimizar esta janela. Para desligar o sistema,\nvolte aqui e clique em Encerrar.",
            SS_LEFT,
            30,
            113,
            425,
            47,
            0,
            small_font,
        )
        self._add_control(
            "BUTTON",
            "Abrir o TRÓPICO",
            WS_VISIBLE | WS_TABSTOP | BS_PUSHBUTTON,
            30,
            181,
            185,
            43,
            self.BUTTON_OPEN,
            button_font,
        )
        self._add_control(
            "BUTTON",
            "Encerrar",
            WS_VISIBLE | WS_TABSTOP | BS_PUSHBUTTON,
            229,
            181,
            115,
            43,
            self.BUTTON_STOP,
            button_font,
        )

        user32.ShowWindow(self.hwnd, 5)
        user32.UpdateWindow(self.hwnd)
        self.open_browser()

        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))

        for font in self._fonts:
            gdi32.DeleteObject(font)
        gdi32.DeleteObject(self._background_brush)


def show_fatal_error(error: Exception) -> None:
    message = f"O aplicativo não conseguiu iniciar.\n\nDetalhes: {error}"
    if os.name == "nt":
        ctypes.windll.user32.MessageBoxW(
            None,
            message,
            f"Erro ao iniciar {APP_NAME}",
            0x00000010,
        )
    else:
        print(f"Erro ao iniciar {APP_NAME}: {error}", file=sys.stderr)


def main() -> int:
    data_dir = data_directory()
    data_dir.mkdir(parents=True, exist_ok=True)
    _mutex_handle, is_first_instance = acquire_windows_mutex()

    if not is_first_instance:
        running_url = read_running_url(data_dir)
        if running_url:
            webbrowser.open(running_url, new=2)
        return 0

    port_file = data_dir / "server.port"
    try:
        app = build_application(data_dir)
        server, port = create_server(app)
        port_file.write_text(str(port), encoding="ascii")
        server_thread = threading.Thread(
            target=server.serve_forever,
            name="tropico-local-server",
            daemon=True,
        )
        server_thread.start()
        DesktopWindow(server, f"http://{HOST}:{port}/", port_file).run()
        server.shutdown()
        server_thread.join(timeout=3)
        return 0
    except Exception as error:
        show_fatal_error(error)
        return 1
    finally:
        port_file.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
