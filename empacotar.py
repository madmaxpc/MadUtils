#!/usr/bin/env python3
"""Gera os dois aplicativos MadUtils 2.0: Arch Linux x64 e Windows x64."""

import hashlib
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import textwrap
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".pack-cache"
DIST = ROOT / "dist"
REPO = "https://repo.msys2.org/mingw/mingw64"
ZIG_URL = "https://ziglang.org/download/0.17.1/zig-x86_64-linux-0.17.1.tar.xz"
SEED = (
    "mingw-w64-x86_64-python",
    "mingw-w64-x86_64-python-gobject",
    "mingw-w64-x86_64-python-cairo",
    "mingw-w64-x86_64-gtk3",
)
SKIP = {
    "mingw-w64-x86_64-adwaita-icon-theme",
    "mingw-w64-x86_64-adwaita-icon-theme-legacy",
    "mingw-w64-x86_64-librsvg",
    "mingw-w64-x86_64-gtk-update-icon-cache",
    "mingw-w64-x86_64-hicolor-icon-theme",
}

LAUNCHER = r"""
#include <windows.h>
#include <wchar.h>

static void fail(const wchar_t *text) {
    MessageBoxW(NULL, text, L"MadUtils 2.0", MB_ICONERROR | MB_OK);
}

int WINAPI WinMain(HINSTANCE instance, HINSTANCE previous, LPSTR command, int show) {
    wchar_t exe[MAX_PATH];
    wchar_t root[MAX_PATH];
    wchar_t mingw[MAX_PATH];
    wchar_t python[MAX_PATH];
    wchar_t script[MAX_PATH];
    wchar_t log_path[MAX_PATH];
    wchar_t path[32768];
    wchar_t merged[32768];
    wchar_t value[MAX_PATH];
    (void)instance;
    (void)previous;
    (void)command;
    (void)show;

    if (!GetModuleFileNameW(NULL, exe, MAX_PATH)) {
        fail(L"Não encontrei a pasta do MadUtils.");
        return 1;
    }
    lstrcpynW(root, exe, MAX_PATH);
    wchar_t *slash = wcsrchr(root, L'\\');
    if (slash) *slash = 0;

    wsprintfW(mingw, L"%s\\mingw64", root);
    wsprintfW(python, L"%s\\bin\\python.exe", mingw);
    wsprintfW(script, L"%s\\madutils.py", root);
    wsprintfW(log_path, L"%s\\madutils.log", root);
    if (GetFileAttributesW(python) == INVALID_FILE_ATTRIBUTES) {
        fail(L"Não encontrei o Python que acompanha o MadUtils.");
        return 1;
    }
    if (GetFileAttributesW(script) == INVALID_FILE_ATTRIBUTES) {
        fail(L"Não encontrei o madutils.py ao lado do programa.");
        return 1;
    }

    GetEnvironmentVariableW(L"PATH", path, 32768);
    merged[0] = 0;
    wcsncat(merged, mingw, 32767);
    wcsncat(merged, L"\\bin;", 32767 - wcslen(merged));
    wcsncat(merged, path, 32767 - wcslen(merged));
    SetEnvironmentVariableW(L"PATH", merged);
    SetEnvironmentVariableW(L"PYTHONHOME", mingw);
    SetEnvironmentVariableW(L"PYTHONUTF8", L"1");
    wsprintfW(value, L"%s\\lib\\girepository-1.0", mingw);
    SetEnvironmentVariableW(L"GI_TYPELIB_PATH", value);
    wsprintfW(value, L"%s\\share", mingw);
    SetEnvironmentVariableW(L"XDG_DATA_DIRS", value);
    wsprintfW(value, L"%s\\share\\glib-2.0\\schemas", mingw);
    SetEnvironmentVariableW(L"GSETTINGS_SCHEMA_DIR", value);
    wsprintfW(value, L"%s\\etc\\fonts", mingw);
    SetEnvironmentVariableW(L"FONTCONFIG_PATH", value);

    HANDLE log = CreateFileW(log_path, GENERIC_WRITE, FILE_SHARE_READ, NULL,
                              CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    HANDLE nul = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ, NULL,
                              OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    STARTUPINFOW startup;
    PROCESS_INFORMATION process;
    ZeroMemory(&startup, sizeof(startup));
    ZeroMemory(&process, sizeof(process));
    startup.cb = sizeof(startup);
    startup.dwFlags = STARTF_USESTDHANDLES;
    startup.hStdInput = nul;
    startup.hStdOutput = log;
    startup.hStdError = log;

    wchar_t args[MAX_PATH * 2];
    wsprintfW(args, L"\"%s\" \"%s\"", python, script);
    BOOL ok = CreateProcessW(python, args, NULL, NULL, TRUE, CREATE_NO_WINDOW,
                              NULL, root, &startup, &process);
    if (nul != INVALID_HANDLE_VALUE) CloseHandle(nul);
    if (!ok) {
        if (log != INVALID_HANDLE_VALUE) CloseHandle(log);
        fail(L"Não foi possível iniciar o MadUtils.");
        return 1;
    }
    WaitForSingleObject(process.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(process.hProcess, &code);
    CloseHandle(process.hProcess);
    CloseHandle(process.hThread);
    if (log != INVALID_HANDLE_VALUE) CloseHandle(log);
    if (code == 0) {
        DeleteFileW(log_path);
        return 0;
    }
    fail(L"O MadUtils não abriu. O detalhe ficou em madutils.log, na mesma pasta.");
    return (int)code;
}
"""


def log(text):
    print(text, flush=True)


def download(url, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return
    partial = dest.with_suffix(dest.suffix + ".part")
    log(f"baixando {dest.name}")
    urllib.request.urlretrieve(url, partial)
    partial.replace(dest)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_desc(path):
    data = {}
    key = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("%") and line.endswith("%"):
            key = line.strip("%")
            data[key] = []
        elif key and line:
            data[key].append(line)
    return data


def package_name(item):
    return item.split(">")[0].split("=")[0].split("<")[0]


def load_db():
    archive = CACHE / "mingw64.db.tar.zst"
    download(f"{REPO}/mingw64.db.tar.zst", archive)
    folder = CACHE / "mingwdb"
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    subprocess.run(["tar", "--zstd", "-xf", str(archive), "-C", str(folder)], check=True)
    packages = {}
    for desc in folder.glob("*/desc"):
        data = parse_desc(desc)
        packages[data["NAME"][0]] = data
    return packages


def closure(packages):
    seen = []
    known = set()
    stack = list(SEED)
    while stack:
        name = stack.pop()
        if name in known or name in SKIP:
            continue
        known.add(name)
        if name not in packages:
            raise SystemExit(f"Pacote ausente no repositório: {name}")
        seen.append(name)
        for item in packages[name].get("DEPENDS", []):
            stack.append(package_name(item))
    return seen


def fetch_runtime(packages, names):
    folder = CACHE / "pkgs"
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    for index, name in enumerate(names, start=1):
        data = packages[name]
        filename = data["FILENAME"][0]
        dest = folder / filename
        download(f"{REPO}/{filename}", dest)
        digest = sha256(dest)
        expect = data["SHA256SUM"][0]
        if digest != expect:
            dest.unlink()
            raise SystemExit(f"Soma SHA256 diferente em {filename}")
        files.append(dest)
        log(f"pacote {index}/{len(names)} {name}")
    return files


def materialize(root):
    links = [path for path in root.rglob("*") if path.is_symlink()]
    for link in links:
        target = link.resolve()
        if not target.exists():
            continue
        link.unlink()
        if target.is_dir():
            shutil.copytree(target, link, symlinks=False)
        else:
            shutil.copy2(target, link)


def slim(mingw):
    for relative in ("share/doc", "share/man", "share/info", "share/gtk-doc", "include"):
        path = mingw / relative
        if path.exists():
            shutil.rmtree(path)
    for archive in mingw.glob("lib/**/*.a"):
        archive.unlink()
    for lib in (mingw / "lib").glob("python3.*"):
        for name in ("test", "tests", "idlelib", "ensurepip", "turtledemo"):
            path = lib / name
            if path.exists():
                shutil.rmtree(path)


def zig_cc():
    archive = CACHE / "zig-x86_64-linux-0.17.1.tar.xz"
    download(ZIG_URL, archive)
    folder = CACHE / "zig"
    binary = folder / "zig-x86_64-linux-0.17.1" / "zig"
    if not binary.exists():
        folder.mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "-xf", str(archive), "-C", str(folder)], check=True)
    return binary


def session_env():
    env = os.environ.copy()
    runtime = env.get("XDG_RUNTIME_DIR") or "/run/user/1000"
    env.setdefault("DISPLAY", ":1")
    env.setdefault("WAYLAND_DISPLAY", "wayland-1")
    env.setdefault("XDG_RUNTIME_DIR", runtime)
    env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={runtime}/bus")
    return env


def write_arch_script(folder):
    launcher = folder / "MadUtils"
    launcher.write_text(
        textwrap.dedent(
            """\
            #!/bin/bash
            cd "$(dirname "$(readlink -f "$0")")"
            if ! command -v python3 >/dev/null; then
                echo "Falta o Python 3." >&2
                exit 1
            fi
            if ! command -v ping >/dev/null || ! command -v ip >/dev/null; then
                echo "Faltam os comandos ping e ip (iputils e iproute2)." >&2
                exit 1
            fi
            if ! python3 -c 'import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk' >/dev/null 2>&1; then
                echo "Faltam GTK 3 e PyGObject." >&2
                exit 1
            fi
            exec python3 "$PWD/madutils.py"
            """
        ),
        encoding="utf-8",
    )
    launcher.chmod(launcher.stat().st_mode | stat.S_IEXEC)


def write_desktop(folder, executable):
    desktop = folder / "MadUtils.desktop"
    desktop.write_text(
        "\n".join(
            [
                "[Desktop Entry]",
                "Type=Application",
                "Version=1.0",
                "Name=MadUtils 2.0",
                "Comment=Observar ativos, portas e latência na rede local",
                f"Exec={executable}",
                "Icon=network-wired",
                "Terminal=false",
                "StartupNotify=true",
                "Categories=Network;System;",
                "",
            ]
        ),
        encoding="utf-8",
    )


def ensure_pyinstaller():
    """Instala o PyInstaller no cache quando um clone novo ainda não o tem."""
    binary = CACHE / "venv" / "bin" / "pyinstaller"
    if binary.exists():
        return binary
    venv = CACHE / "venv"
    log("preparando o PyInstaller do aplicativo Arch")
    if not venv.exists():
        created = subprocess.run(
            [sys.executable, "-m", "venv", "--system-site-packages", str(venv)]
        )
        if created.returncode != 0:
            log("não foi possível criar o ambiente do PyInstaller")
            return None
    pip = venv / "bin" / "pip"
    if not pip.exists():
        log("o ambiente do PyInstaller não tem pip")
        return None
    installed = subprocess.run([str(pip), "install", "pyinstaller==6.22.3"])
    if installed.returncode != 0 or not binary.exists():
        log("não foi possível instalar o PyInstaller")
        return None
    return binary


def build_arch():
    folder = DIST / "MadUtils-2.0-archlinux-x64"
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    pyinstaller = ensure_pyinstaller()
    frozen = None
    if pyinstaller is not None:
        work = CACHE / "pyinstaller"
        if work.exists():
            shutil.rmtree(work)
        work.mkdir(parents=True)
        log("congelando o aplicativo Arch")
        completed = subprocess.run(
            [
                str(pyinstaller),
                "--noconfirm",
                "--clean",
                "--windowed",
                "--name",
                "MadUtils",
                "--collect-all",
                "gi",
                "--distpath",
                str(work / "dist"),
                "--workpath",
                str(work / "work"),
                "--specpath",
                str(work),
                str(ROOT / "madutils.py"),
            ],
            cwd=ROOT,
        )
        candidate = work / "dist" / "MadUtils" / "MadUtils"
        if completed.returncode == 0 and candidate.exists():
            frozen = work / "dist" / "MadUtils"
    if frozen is not None:
        for item in frozen.iterdir():
            shutil.move(str(item), folder / item.name)
        binary = folder / "MadUtils"
        binary.chmod(binary.stat().st_mode | stat.S_IEXEC)
        log("prova do aplicativo Arch")
        proof = subprocess.run(
            ["timeout", "6", str(binary)],
            cwd=folder,
            env=session_env(),
            capture_output=True,
        )
        error = (proof.stderr or b"").decode("utf-8", "replace") + (proof.stdout or b"").decode("utf-8", "replace")
        if proof.returncode not in (0, 124) or "Traceback" in error:
            log(f"binário Arch saiu com {proof.returncode}")
            if error.strip():
                log(error.strip()[-800:])
            log("o Arch fica com o lançador e o Python do sistema")
            shutil.rmtree(folder)
            folder.mkdir()
            frozen = None
    if frozen is None:
        shutil.copy2(ROOT / "madutils.py", folder / "madutils.py")
        write_arch_script(folder)
    note = folder / "LEIA-ME.txt"
    note.write_text(
        "MadUtils 2.0 para Arch Linux x64.\n\n"
        "Nesta pasta, execute:\n\n"
        "    ./MadUtils\n\n"
        "O programa observa a rede local. Ele não altera serviços.\n",
        encoding="utf-8",
    )
    write_desktop(folder, folder / "MadUtils")
    archive = DIST / "MadUtils-2.0-archlinux-x64.tar.gz"
    if archive.exists():
        archive.unlink()
    with tarfile.open(archive, "w:gz") as bundle:
        bundle.add(folder, arcname=folder.name)
    log(f"ARCH {archive}")
    return folder


def build_windows(packages):
    names = closure(packages)
    files = fetch_runtime(packages, names)
    folder = DIST / "MadUtils-2.0-windows-x64"
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    for archive in files:
        subprocess.run(["tar", "--zstd", "-xf", str(archive), "-C", str(folder)], check=True)
    slim(folder / "mingw64")
    materialize(folder)
    shutil.copy2(ROOT / "madutils.py", folder / "madutils.py")
    source = CACHE / "launcher.c"
    source.write_text(LAUNCHER.lstrip("\n"), encoding="utf-8")
    log("compilando MadUtils.exe")
    subprocess.run(
        [
            str(zig_cc()),
            "cc",
            "-target",
            "x86_64-windows-gnu",
            "-O2",
            "-s",
            "-Wl,--subsystem,windows",
            "-o",
            str(folder / "MadUtils.exe"),
            str(source),
        ],
        check=True,
    )
    (folder / "LEIA-ME.txt").write_text(
        "MadUtils 2.0 para Windows x64.\n\n"
        "Abra MadUtils.exe. O Python e o GTK já vêm nesta pasta.\n"
        "O programa observa a rede local. Ele não altera serviços.\n\n"
        "Se a janela não abrir, o arquivo madutils.log nesta pasta explica o motivo.\n",
        encoding="utf-8-sig",
    )
    archive = DIST / "MadUtils-2.0-windows-x64.zip"
    if archive.exists():
        archive.unlink()
    log("compactando o aplicativo Windows")
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
        for path in folder.rglob("*"):
            if path.is_file():
                bundle.write(path, f"{folder.name}/{path.relative_to(folder).as_posix()}")
    log(f"WINDOWS {archive}")
    return folder


def main():
    DIST.mkdir(parents=True, exist_ok=True)
    arch = build_arch()
    windows = build_windows(load_db())
    exe = windows / "MadUtils.exe"
    kind = subprocess.run(["file", "-b", str(exe)], capture_output=True, text=True)
    log(f"EXE {kind.stdout.strip()}")
    for path in (arch / "MadUtils", exe):
        log(f"ARTEFATO {path} {path.stat().st_size} bytes")
    log("DONE")


if __name__ == "__main__":
    sys.exit(main())
