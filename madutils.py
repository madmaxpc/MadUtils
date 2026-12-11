#!/usr/bin/env python3
"""MadUtils 2.0: observação da rede local."""

import ipaddress
import json
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

VERSION = "2.0"


def _prepare_runtime():
    """No Windows, aponta o GTK portátil que viaja com o programa."""
    if sys.platform != "win32":
        return
    mingw = Path(__file__).resolve().parent / "mingw64"
    if not mingw.is_dir():
        return
    bin_dir = mingw / "bin"
    os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
    os.environ["PYTHONUTF8"] = "1"
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(bin_dir))
    typelib = mingw / "lib" / "girepository-1.0"
    if typelib.is_dir():
        os.environ["GI_TYPELIB_PATH"] = str(typelib)
    share = mingw / "share"
    if share.is_dir():
        os.environ["XDG_DATA_DIRS"] = str(share)
    schemas = share / "glib-2.0" / "schemas"
    if schemas.is_dir():
        os.environ["GSETTINGS_SCHEMA_DIR"] = str(schemas)
    fonts = mingw / "etc" / "fonts"
    if fonts.is_dir():
        os.environ["FONTCONFIG_PATH"] = str(fonts)
    _windows_pixbuf(mingw)


def _windows_pixbuf(mingw):
    caches = list((mingw / "lib").glob("gdk-pixbuf-2.0/*/loaders.cache"))
    if not caches:
        return
    source = caches[0]
    generated = source.with_name("loaders.madutils.cache")
    query = mingw / "bin" / "gdk-pixbuf-query-loaders.exe"
    if query.is_file():
        completed = subprocess.run(
            [str(query)],
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if completed.returncode == 0 and completed.stdout:
            generated.write_bytes(completed.stdout)
            os.environ["GDK_PIXBUF_MODULE_FILE"] = str(generated)
            return
    text = source.read_text(encoding="utf-8", errors="replace")
    current = str(mingw).replace("\\", "/")
    for prefix in ("/mingw64", "C:/msys64/mingw64", "C:\\msys64\\mingw64"):
        text = text.replace(prefix, current)
    generated.write_text(text, encoding="utf-8")
    os.environ["GDK_PIXBUF_MODULE_FILE"] = str(generated)


_prepare_runtime()

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk

# Porta, serviço e o risco de deixá-la acessível na rede.
# O texto descreve a exposição. Não testa nem explora a falha.
PORTS = (
    (21, "FTP", "Alto", "Arquivos e senhas podem trafegar sem criptografia."),
    (22, "SSH", "Médio", "Acesso remoto ao sistema. Convém restringir quem pode conectar."),
    (23, "Telnet", "Alto", "Acesso remoto sem criptografia."),
    (25, "SMTP", "Médio", "Serviço de e-mail aceitando conexão na rede."),
    (53, "DNS", "Médio", "Servidor de nomes acessível. Pode ser usado para consultas abertas."),
    (80, "HTTP", "Baixo", "Site sem criptografia."),
    (110, "POP3", "Médio", "E-mail sem criptografia."),
    (135, "RPC", "Alto", "Serviço de administração do Windows exposto."),
    (139, "NetBIOS", "Alto", "Compartilhamento antigo do Windows."),
    (143, "IMAP", "Médio", "E-mail sem criptografia."),
    (443, "HTTPS", "Baixo", "Site com criptografia."),
    (445, "SMB", "Alto", "Compartilhamento de arquivos do Windows."),
    (631, "IPP", "Médio", "Impressora de rede aceitando trabalhos."),
    (1433, "SQL Server", "Alto", "Banco de dados exposto na rede."),
    (3306, "MySQL", "Alto", "Banco de dados exposto na rede."),
    (3389, "RDP", "Alto", "Área de trabalho remota do Windows."),
    (5432, "PostgreSQL", "Alto", "Banco de dados exposto na rede."),
    (5900, "VNC", "Alto", "Controle remoto da tela, muitas vezes com senha fraca."),
    (6379, "Redis", "Alto", "Banco em memória. Costuma aceitar comandos sem senha."),
    (8080, "HTTP alternativo", "Médio", "Aplicação web em porta alternativa."),
    (8443, "HTTPS alternativo", "Baixo", "Aplicação web criptografada em porta alternativa."),
    (11434, "Ollama", "Médio", "API de modelos de linguagem acessível na rede."),
    (27017, "MongoDB", "Alto", "Banco de dados exposto na rede."),
)


def _run(args, **kwargs):
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(args, **kwargs)


def ping_command(count, wait_seconds, address):
    address = str(address)
    if sys.platform == "win32":
        command = ["ping", "-n", str(count), "-w", str(int(wait_seconds * 1000))]
        try:
            parsed = ipaddress.ip_address(address)
        except ValueError:
            parsed = None
        if isinstance(parsed, ipaddress.IPv6Address):
            command.append("-6")
        elif isinstance(parsed, ipaddress.IPv4Address):
            command.append("-4")
        command.append(address)
        return command
    return ["ping", "-c", str(count), "-W", str(wait_seconds), address]


def _windows_choose():
    """Endereço, rede, interface, gateway e DNS do adaptador IPv4 em uso."""
    import ctypes
    from ctypes import wintypes

    af_inet = 2
    af_inet6 = 23
    no_error = 0
    error_buffer_overflow = 111
    include_prefix = 0x0010
    include_gateways = 0x0080
    if_oper_up = 1
    if_type_loopback = 24

    class Sockaddr(ctypes.Structure):
        _fields_ = [("sa_family", wintypes.USHORT), ("sa_data", ctypes.c_byte * 14)]

    class SockaddrIn(ctypes.Structure):
        _fields_ = [
            ("sin_family", wintypes.USHORT),
            ("sin_port", wintypes.USHORT),
            ("sin_addr", ctypes.c_ubyte * 4),
            ("sin_zero", ctypes.c_char * 8),
        ]

    class SockaddrIn6(ctypes.Structure):
        _fields_ = [
            ("sin6_family", wintypes.USHORT),
            ("sin6_port", wintypes.USHORT),
            ("sin6_flowinfo", wintypes.DWORD),
            ("sin6_addr", ctypes.c_ubyte * 16),
            ("sin6_scope_id", wintypes.DWORD),
        ]

    class SocketAddress(ctypes.Structure):
        _fields_ = [("lpSockaddr", ctypes.POINTER(Sockaddr)), ("iSockaddrLength", ctypes.c_int)]

    class AdapterAddress(ctypes.Structure):
        pass

    AdapterAddress._fields_ = [
        ("Length", wintypes.ULONG),
        ("Reserved", wintypes.DWORD),
        ("Next", ctypes.POINTER(AdapterAddress)),
        ("Address", SocketAddress),
    ]

    class UnicastAddress(ctypes.Structure):
        pass

    UnicastAddress._fields_ = [
        ("Length", wintypes.ULONG),
        ("Flags", wintypes.DWORD),
        ("Next", ctypes.POINTER(UnicastAddress)),
        ("Address", SocketAddress),
        ("PrefixOrigin", ctypes.c_uint),
        ("SuffixOrigin", ctypes.c_uint),
        ("DadState", ctypes.c_uint),
        ("ValidLifetime", wintypes.ULONG),
        ("PreferredLifetime", wintypes.ULONG),
        ("LeaseLifetime", wintypes.ULONG),
        ("OnLinkPrefixLength", ctypes.c_uint8),
    ]

    class Adapter(ctypes.Structure):
        pass

    Adapter._fields_ = [
        ("Length", wintypes.ULONG),
        ("IfIndex", wintypes.DWORD),
        ("Next", ctypes.POINTER(Adapter)),
        ("AdapterName", ctypes.c_char_p),
        ("FirstUnicastAddress", ctypes.POINTER(UnicastAddress)),
        ("FirstAnycastAddress", ctypes.POINTER(AdapterAddress)),
        ("FirstMulticastAddress", ctypes.POINTER(AdapterAddress)),
        ("FirstDnsServerAddress", ctypes.POINTER(AdapterAddress)),
        ("DnsSuffix", ctypes.c_wchar_p),
        ("Description", ctypes.c_wchar_p),
        ("FriendlyName", ctypes.c_wchar_p),
        ("PhysicalAddress", ctypes.c_ubyte * 8),
        ("PhysicalAddressLength", wintypes.ULONG),
        ("Flags", wintypes.ULONG),
        ("Mtu", wintypes.ULONG),
        ("IfType", wintypes.DWORD),
        ("OperStatus", ctypes.c_uint),
        ("Ipv6IfIndex", wintypes.DWORD),
        ("ZoneIndices", wintypes.DWORD * 16),
        ("FirstPrefix", ctypes.c_void_p),
        ("TransmitLinkSpeed", ctypes.c_uint64),
        ("ReceiveLinkSpeed", ctypes.c_uint64),
        ("FirstWinsServerAddress", ctypes.c_void_p),
        ("FirstGatewayAddress", ctypes.POINTER(AdapterAddress)),
    ]

    def ip_from_socket(address):
        if not address.lpSockaddr:
            return None
        family = address.lpSockaddr.contents.sa_family
        if family == af_inet:
            raw = ctypes.cast(address.lpSockaddr, ctypes.POINTER(SockaddrIn)).contents.sin_addr
            return ipaddress.IPv4Address(bytes(raw))
        if family == af_inet6:
            raw = ctypes.cast(address.lpSockaddr, ctypes.POINTER(SockaddrIn6)).contents.sin6_addr
            return ipaddress.IPv6Address(bytes(raw))
        return None

    def walk(first, limit=64):
        found = []
        current = first
        while current and len(found) < limit:
            found.append(current.contents)
            current = current.contents.Next
        return found

    library = ctypes.WinDLL("iphlpapi")
    library.GetAdaptersAddresses.argtypes = [
        wintypes.ULONG,
        wintypes.ULONG,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.ULONG),
    ]
    library.GetAdaptersAddresses.restype = wintypes.ULONG
    size = wintypes.ULONG(15 * 1024)
    result = error_buffer_overflow
    buffer = None
    while result == error_buffer_overflow:
        buffer = ctypes.create_string_buffer(size.value)
        result = library.GetAdaptersAddresses(
            0,
            include_prefix | include_gateways,
            None,
            ctypes.byref(buffer),
            ctypes.byref(size),
        )
    if result != no_error:
        raise OSError(result, "GetAdaptersAddresses")

    adapters = []
    info = Adapter.from_buffer(buffer)
    while True:
        unicast = []
        for item in walk(info.FirstUnicastAddress):
            ip = ip_from_socket(item.Address)
            if ip is not None:
                unicast.append((ip, int(item.OnLinkPrefixLength)))
        adapters.append(
            {
                "name": info.FriendlyName or "",
                "up": info.OperStatus == if_oper_up,
                "loopback": info.IfType == if_type_loopback,
                "unicast": unicast,
                "gateways": [ip for item in walk(info.FirstGatewayAddress) if (ip := ip_from_socket(item.Address))],
                "dns": [ip for item in walk(info.FirstDnsServerAddress) if (ip := ip_from_socket(item.Address))],
            }
        )
        if not info.Next:
            break
        info = info.Next.contents

    candidates = []
    for adapter in adapters:
        if adapter["loopback"]:
            continue
        for ip, prefix in adapter["unicast"]:
            if not isinstance(ip, ipaddress.IPv4Address):
                continue
            if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified:
                continue
            if not 1 <= prefix <= 32:
                continue
            network = ipaddress.ip_network(f"{ip}/{prefix}", strict=False)
            candidates.append((adapter, ip, network))
    if not candidates:
        raise RuntimeError("Não encontrei um endereço IPv4 nesta máquina.")
    up = [item for item in candidates if item[0]["up"]]
    adapter, address, network = (up or candidates)[0]
    gateway = next((str(ip) for ip in adapter["gateways"] if isinstance(ip, ipaddress.IPv4Address)), "")
    if not gateway:
        for other, _ip, _network in up or candidates:
            gateway = next((str(ip) for ip in other["gateways"] if isinstance(ip, ipaddress.IPv4Address)), "")
            if gateway:
                break
    dns = []
    for server in adapter["dns"]:
        text = str(server)
        if text not in dns:
            dns.append(text)
    if not dns:
        for other, _ip, _network in candidates:
            for server in other["dns"]:
                text = str(server)
                if text not in dns:
                    dns.append(text)
    return address, network, adapter["name"], gateway, dns


def _windows_mac_table():
    import ctypes
    from ctypes import wintypes

    class NetRow(ctypes.Structure):
        _fields_ = [
            ("dwIndex", wintypes.DWORD),
            ("dwPhysAddrLen", wintypes.DWORD),
            ("bPhysAddr", ctypes.c_ubyte * 8),
            ("dwAddr", wintypes.DWORD),
            ("dwType", wintypes.DWORD),
        ]

    library = ctypes.WinDLL("iphlpapi")
    library.GetIpNetTable.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), wintypes.BOOL]
    library.GetIpNetTable.restype = wintypes.DWORD
    size = wintypes.DWORD(0)
    result = library.GetIpNetTable(None, ctypes.byref(size), False)
    if result == 232:
        return {}
    buffer = ctypes.create_string_buffer(size.value)
    result = library.GetIpNetTable(buffer, ctypes.byref(size), False)
    if result != 0:
        return {}
    count = ctypes.cast(buffer, ctypes.POINTER(wintypes.DWORD)).contents.value
    rows = ctypes.cast(ctypes.addressof(buffer) + ctypes.sizeof(wintypes.DWORD), ctypes.POINTER(NetRow))
    table = {}
    for index in range(count):
        row = rows[index]
        if row.dwPhysAddrLen != 6 or row.dwType == 2:
            continue
        ip = ".".join(str((row.dwAddr >> (8 * shift)) & 0xFF) for shift in range(4))
        mac = ":".join(f"{row.bPhysAddr[part]:02x}" for part in range(6))
        table[ip] = mac
    return table


def local_network():
    if sys.platform == "win32":
        address, network, _interface, _gateway, _dns = _windows_choose()
        return address, network
    raw = subprocess.check_output(["ip", "-4", "-j", "addr", "show", "scope", "global"], text=True)
    data = json.loads(raw)
    for iface in data:
        for info in iface.get("addr_info", []):
            if info.get("family") == "inet":
                address = ipaddress.ip_address(info["local"])
                network = ipaddress.ip_network(f"{info['local']}/{info['prefixlen']}", strict=False)
                return address, network
    raise RuntimeError("Não encontrei um endereço IPv4 nesta máquina.")


def machine_link():
    if sys.platform == "win32":
        try:
            _address, _network, interface, gateway, _dns = _windows_choose()
        except (OSError, RuntimeError):
            return "", ""
        return interface, gateway
    interface = ""
    try:
        raw = subprocess.check_output(
            ["ip", "-4", "-j", "addr", "show", "scope", "global"],
            text=True,
            timeout=3,
        )
        data = json.loads(raw)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        data = []
    for iface in data:
        for info in iface.get("addr_info", []):
            if info.get("family") == "inet":
                interface = iface.get("ifname") or ""
                break
        if interface:
            break
    gateway = ""
    try:
        route = subprocess.run(
            ["ip", "-4", "route", "show", "default"],
            text=True,
            capture_output=True,
            timeout=3,
        )
        parts = route.stdout.split()
        if "via" in parts:
            gateway = parts[parts.index("via") + 1]
        if not interface and "dev" in parts:
            interface = parts[parts.index("dev") + 1]
    except (OSError, subprocess.TimeoutExpired):
        pass
    return interface, gateway


def this_machine_internet():
    try:
        result = _run(
            ping_command(1, 2, "1.1.1.1"),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=4,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def header_line(network, address, interface, gateway, internet):
    iface = interface or "não identificada"
    gate = gateway or "não identificado"
    if internet is None:
        reach = "verificando"
    elif internet:
        reach = "alcançável"
    else:
        reach = "inalcançável"
    return (
        f"Rede {network}. Host {address}. "
        f"Interface {iface}. Gateway {gate}. {dns_phrase()} Internet {reach}."
    )


def dns_servers():
    if sys.platform == "win32":
        try:
            _address, _network, _interface, _gateway, servers = _windows_choose()
        except (OSError, RuntimeError):
            return []
        return servers
    found = []
    try:
        with open("/etc/resolv.conf", encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return found
    for line in lines:
        parts = line.split()
        if len(parts) < 2 or parts[0] != "nameserver":
            continue
        try:
            server = str(ipaddress.ip_address(parts[1]))
        except ValueError:
            continue
        if server not in found:
            found.append(server)
    return found


def dns_phrase():
    servers = dns_servers()
    if not servers:
        return "DNS não encontrado."
    return f"DNS {', '.join(servers)}."


def in_network(address, network):
    try:
        ip = ipaddress.ip_address(address.strip())
    except ValueError:
        return False
    return ip in network and ip not in (network.network_address, network.broadcast_address)


def ping_destination(text):
    """Aceita IPv4, IPv6 ou um nome, dentro ou fora da rede local."""
    text = text.strip()
    if not text or any(character.isspace() for character in text):
        return None
    try:
        ipaddress.ip_address(text)
        return text
    except ValueError:
        pass
    if len(text) > 253 or ".." in text or text.startswith(".") or text.endswith("."):
        return None
    for label in text.split("."):
        if not label or len(label) > 63:
            return None
        if label.startswith("-") or label.endswith("-"):
            return None
        if not all(character.isalnum() or character == "-" for character in label):
            return None
    return text


def nicknames_path():
    return Path.home() / ".config" / "madutils" / "apelidos.json"


def clean_nickname(text):
    name = " ".join(text.split())
    if not name or len(name) > 40:
        return ""
    if not all(character.isalnum() or character in " -" for character in name):
        return ""
    return name


def load_nicknames(path=None):
    path = nicknames_path() if path is None else Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    names = {}
    for key, value in raw.items():
        try:
            address = str(ipaddress.ip_address(str(key).strip()))
        except ValueError:
            continue
        name = clean_nickname(str(value))
        if name:
            names[address] = name
    return names


def scan_history_path():
    return Path.home() / ".config" / "madutils" / "varredura.json"


def load_previous_scan(path=None):
    path = scan_history_path() if path is None else Path(path)
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return None
    if not isinstance(raw, dict):
        return None
    hosts = {}
    for key, value in raw.items():
        try:
            address = str(ipaddress.ip_address(str(key).strip()))
        except ValueError:
            continue
        if not isinstance(value, dict):
            value = {}
        hosts[address] = {
            "nome": str(value.get("nome", "")),
            "anuncio": clean_announced(value.get("anuncio", "")),
            "mac": str(value.get("mac", "")),
            "visto": clean_seen(value.get("visto", "")),
        }
    return hosts


def seen_now():
    return datetime.now().astimezone().replace(microsecond=0).isoformat(timespec="seconds")


def clean_seen(value):
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        datetime.fromisoformat(text)
    except ValueError:
        return ""
    return text


def format_seen(stamp):
    text = clean_seen(stamp)
    if not text:
        return "—"
    return datetime.fromisoformat(text).strftime("%d/%m/%Y %H:%M")


def save_previous_scan(rows, path=None):
    path = scan_history_path() if path is None else Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = {}
    for host, name, announced, mac, seen, _delay in sorted(rows, key=lambda item: ipaddress.ip_address(item[0])):
        ordered[host] = {
            "nome": name,
            "anuncio": clean_announced(announced),
            "mac": mac,
            "visto": clean_seen(seen),
        }
    path.write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def compare_scans(rows, previous):
    current = {
        host: (name, announced, mac, seen, delay)
        for host, name, announced, mac, seen, delay in rows
    }
    if previous is None:
        return [
            (host, "—", name, announced, mac, format_seen(seen), format_delay(delay), "#5C6570")
            for host, name, announced, mac, seen, delay in sorted(rows, key=lambda item: ipaddress.ip_address(item[0]))
        ]
    compared = []
    for host in sorted(set(current) | set(previous), key=ipaddress.ip_address):
        if host in current and host in previous:
            name, announced, mac, seen, delay = current[host]
            shown = format_delay(delay)
            if mac_changed(previous[host].get("mac", ""), mac):
                compared.append((host, "MAC trocado", name, announced, mac, format_seen(seen), shown, "#e2b15a"))
            else:
                compared.append((host, "Presente", name, announced, mac, format_seen(seen), shown, "#1A56A8"))
        elif host in current:
            name, announced, mac, seen, delay = current[host]
            compared.append((host, "Novo", name, announced, mac, format_seen(seen), format_delay(delay), "#1B7F4E"))
        else:
            remembered = previous[host]
            compared.append(
                (
                    host,
                    "Ausente",
                    remembered["nome"],
                    remembered.get("anuncio", ""),
                    remembered["mac"],
                    format_seen(remembered.get("visto", "")),
                    "—",
                    "#C0392B",
                )
            )
    return compared


def mac_key(value):
    return "".join(character for character in str(value or "").lower() if character in "0123456789abcdef")


def mac_changed(before, after):
    old = mac_key(before)
    new = mac_key(after)
    return bool(old and new and old != new)


def situation_markup(label, color):
    return f'<span foreground="{color}" weight="bold">{GLib.markup_escape_text(label)}</span>'


def same_address(left, right):
    if left is None or right is None or left == "" or right == "":
        return False
    try:
        return ipaddress.ip_address(str(left)) == ipaddress.ip_address(str(right))
    except ValueError:
        return False


def own_address_markup(address, own):
    shown = GLib.markup_escape_text(str(address))
    if not same_address(address, own):
        return shown
    return f'{shown} <span foreground="#e2b15a" weight="bold">esta máquina</span>'


ASSET_COLUMNS = (
    "Endereço IP",
    "Estado",
    "Visto em",
    "Tempo",
    "Rótulo",
    "Nome DNS",
    "Nome anunciado",
    "MAC",
)
ASSET_FILTERS = (
    ("todos", "Todos"),
    ("novos", "Novos"),
    ("ausentes", "Ausentes"),
    ("rotulo", "Com rótulo"),
)


def asset_visible(situation, nickname, mode):
    if mode == "novos":
        return situation == "Novo"
    if mode == "ausentes":
        return situation == "Ausente"
    if mode == "rotulo":
        return bool(str(nickname or "").strip())
    return True
PORT_COLUMNS = ("Endereço", "Porta", "Estado", "Mudança", "Serviço", "Exposição", "Nota")
PORT_STATE_COLOR = {"Aberta": "#1B7F4E", "Fechada": "#C0392B"}
PORT_CHANGE_COLOR = {"Abriu": "#1B7F4E", "Fechou": "#C0392B", "—": "#5C6570"}


def clean_cell(value):
    return str(value).replace("\t", " ").replace("\r", " ").replace("\n", " ")


def table_text(headers, rows):
    lines = ["\t".join(clean_cell(header) for header in headers)]
    for row in rows:
        lines.append("\t".join(clean_cell(value) for value in row))
    return "\n".join(lines)


def result_text(summary, headers, rows):
    summary = " ".join((summary or "").split())
    table = table_text(headers, rows) if rows else ""
    if summary and table:
        return f"{summary}\n\n{table}\n"
    if table:
        return f"{table}\n"
    if summary:
        return f"{summary}\n"
    return ""


def reading_filename(kind, moment=None):
    if kind not in ("ativos", "portas"):
        raise ValueError(kind)
    moment = datetime.now().astimezone() if moment is None else moment
    return f"madutils-{kind}-{moment.strftime('%Y%m%d-%H%M')}.txt"


def nicknames_filename(moment=None):
    moment = datetime.now().astimezone() if moment is None else moment
    return f"madutils-rotulos-{moment.strftime('%Y%m%d-%H%M')}.json"


def merge_nicknames(current, incoming):
    merged = dict(current)
    merged.update(incoming)
    return merged


def nickname_import_message(count):
    if count == 1:
        return "1 rótulo importado."
    return f"{count} rótulos importados."


def write_reading(path, text):
    Path(path).write_text(text, encoding="utf-8")


def paint_address(_column, cell, model, iterator, window):
    own = getattr(window, "address", None)
    cell.set_property("markup", own_address_markup(model.get_value(iterator, 0), own))


def paint_situation(_column, cell, model, iterator, _data):
    cell.set_property("markup", situation_markup(model.get_value(iterator, 1), model.get_value(iterator, 8)))


def _state_counts(compared):
    alive = sum(1 for _host, situation, *_rest in compared if situation != "Ausente")
    news = sum(1 for _host, situation, *_rest in compared if situation == "Novo")
    stayed = sum(1 for _host, situation, *_rest in compared if situation == "Presente")
    changed = sum(1 for _host, situation, *_rest in compared if situation == "MAC trocado")
    gone = sum(1 for _host, situation, *_rest in compared if situation == "Ausente")
    return alive, news, stayed, changed, gone


def _count_label(count, one, many):
    return f"{count} {one if count == 1 else many}"


def _answered_label(alive):
    if alive == 0:
        return "Nenhum endereço respondeu"
    if alive == 1:
        return "1 endereço respondeu"
    return f"{alive} endereços responderam"


def _summary_parts(compared):
    _alive, news, stayed, changed, gone = _state_counts(compared)
    parts = [
        (_count_label(news, "novo", "novos"), "#1B7F4E"),
        (_count_label(stayed, "presente", "presentes"), "#1A56A8"),
    ]
    if changed:
        label = _count_label(changed, "com MAC trocado", "com MAC trocado")
        parts.append((label, "#e2b15a"))
    parts.append((_count_label(gone, "ausente", "ausentes"), "#C0392B"))
    return parts


def scan_summary(compared, first_scan):
    alive, _news, _stayed, _changed, _gone = _state_counts(compared)
    if first_scan:
        return f"{_answered_label(alive)}. Primeira leitura registrada."
    listed = ", ".join(text for text, _color in _summary_parts(compared))
    return f"{_answered_label(alive)}: {listed}."


def scan_summary_markup(compared, first_scan):
    if first_scan:
        return GLib.markup_escape_text(scan_summary(compared, True))
    alive, _news, _stayed, _changed, _gone = _state_counts(compared)
    colored = ", ".join(situation_markup(text, color) for text, color in _summary_parts(compared))
    return f"{GLib.markup_escape_text(_answered_label(alive))}: {colored}."


def _change_names(compared, situation, nicknames):
    names = []
    for host, state, *_rest in compared:
        if state != situation:
            continue
        alias = nicknames.get(host, "")
        names.append(f"{alias} ({host})" if alias else host)
    return names


def _name_list(names, limit=8):
    shown = ", ".join(names[:limit])
    extra = len(names) - limit
    if extra > 0:
        return f"{shown} e mais {extra}"
    return shown


def _mac_phrases(compared, previous, nicknames):
    phrases = []
    remembered = previous or {}
    for host, state, _name, _announced, mac, *_rest in compared:
        if state != "MAC trocado":
            continue
        alias = nicknames.get(host, "")
        who = f"{alias} ({host})" if alias else host
        before = str(remembered.get(host, {}).get("mac", ""))
        if before:
            phrases.append(f"{who}, {before} para {mac}")
        else:
            phrases.append(who)
    return phrases


def change_notice(compared, nicknames, previous=None):
    parts = []
    news = _change_names(compared, "Novo", nicknames)
    gone = _change_names(compared, "Ausente", nicknames)
    changed = _mac_phrases(compared, previous, nicknames)
    if news:
        parts.append(f"Novo: {_name_list(news)}.")
    if gone:
        parts.append(f"Ausente: {_name_list(gone)}.")
    if changed:
        parts.append(f"MAC trocado: {_name_list(changed)}.")
    return " ".join(parts)


def change_notice_markup(compared, nicknames, previous=None):
    parts = []
    news = _change_names(compared, "Novo", nicknames)
    gone = _change_names(compared, "Ausente", nicknames)
    changed = _mac_phrases(compared, previous, nicknames)
    if news:
        parts.append(situation_markup(f"Novo: {_name_list(news)}.", "#1B7F4E"))
    if gone:
        parts.append(situation_markup(f"Ausente: {_name_list(gone)}.", "#C0392B"))
    if changed:
        parts.append(situation_markup(f"MAC trocado: {_name_list(changed)}.", "#e2b15a"))
    return " ".join(parts)


def save_nicknames(names, path=None):
    path = nicknames_path() if path is None else Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = {
        address: names[address]
        for address in sorted(names, key=ipaddress.ip_address)
    }
    path.write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ping_delay(report):
    times = [_ping_number(match.group("ms")) for match in _PING_TIME.finditer(report or "")]
    return times[0] if times else None


def format_delay(value):
    if value is None:
        return "—"
    return f"{_ping_ms(value)} ms"


def ping_once(address):
    """Resposta de um pacote: se respondeu e o tempo em milissegundos."""
    completed = _run(
        ping_command(1, 1, address),
        text=True,
        capture_output=True,
    )
    text = f"{completed.stdout or ''}\n{completed.stderr or ''}"
    delay = ping_delay(text)
    if delay is not None:
        return True, delay
    return completed.returncode == 0, None


def lookup_name(address):
    try:
        name = socket.gethostbyaddr(str(address))[0]
    except (socket.herror, socket.gaierror, OSError):
        return ""
    if name == str(address):
        return ""
    return name


def clean_announced(value):
    text = " ".join(str(value or "").split())
    if text.endswith("."):
        text = text[:-1]
    if not text or len(text) > 80:
        return ""
    if any(ord(character) < 32 for character in text):
        return ""
    lowered = text.lower()
    if lowered.endswith(".in-addr.arpa") or lowered.endswith(".ip6.arpa"):
        return ""
    try:
        if str(ipaddress.ip_address(text)) == text:
            return ""
    except ValueError:
        pass
    return text


def _encode_dns_name(name):
    parts = []
    for label in name.rstrip(".").split("."):
        raw = label.encode("idna")
        if not raw or len(raw) > 63:
            return b""
        parts.append(bytes([len(raw)]) + raw)
    return b"".join(parts) + b"\x00"


def _read_dns_name(packet, offset, hops=0):
    labels = []
    seen = set()
    cursor = offset
    jumped = False
    end = offset
    while hops < 16:
        if cursor >= len(packet):
            return "", offset
        length = packet[cursor]
        if length == 0:
            if not jumped:
                end = cursor + 1
            return ".".join(labels), end
        if length & 0xC0 == 0xC0:
            if cursor + 1 >= len(packet):
                return "", offset
            pointer = ((length & 0x3F) << 8) | packet[cursor + 1]
            if pointer in seen or pointer >= len(packet):
                return "", offset
            seen.add(pointer)
            if not jumped:
                end = cursor + 2
            cursor = pointer
            jumped = True
            hops += 1
            continue
        cursor += 1
        if cursor + length > len(packet):
            return "", offset
        try:
            labels.append(packet[cursor:cursor + length].decode("idna"))
        except UnicodeError:
            return "", offset
        cursor += length
        hops += 1
    return "", offset


def _ptr_from_mdns(packet, query_id):
    if len(packet) < 12:
        return ""
    tid, flags, questions, answers, _ns, _ar = struct.unpack(">HHHHHH", packet[:12])
    if tid != query_id or not flags & 0x8000:
        return ""
    offset = 12
    for _question in range(questions):
        _name, offset = _read_dns_name(packet, offset)
        offset += 4
        if offset > len(packet):
            return ""
    found = []
    for _answer in range(answers):
        _name, offset = _read_dns_name(packet, offset)
        if offset + 10 > len(packet):
            break
        rtype, _rclass, _ttl, length = struct.unpack(">HHIH", packet[offset:offset + 10])
        offset += 10
        if offset + length > len(packet):
            break
        if rtype == 12:
            ptr, _ignored = _read_dns_name(packet, offset)
            cleaned = clean_announced(ptr)
            if cleaned:
                found.append(cleaned)
        offset += length
    for name in found:
        if name.lower().endswith(".local"):
            return name
    return found[0] if found else ""


def announced_name(address, source=None, timeout=0.7):
    """Nome que o aparelho anuncia por mDNS. Não prova identidade."""
    try:
        ip = ipaddress.ip_address(str(address))
    except ValueError:
        return ""
    if ip.version != 4 or not ip.is_private:
        return ""
    octets = str(ip).split(".")
    query_name = ".".join(reversed(octets)) + ".in-addr.arpa"
    encoded = _encode_dns_name(query_name)
    if not encoded:
        return ""
    query_id = int.from_bytes(os.urandom(2), "big")
    packet = struct.pack(">HHHHHH", query_id, 0, 1, 0, 0, 0)
    packet += encoded + struct.pack(">HH", 12, 0x8001)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("", 0))
        sock.settimeout(timeout)
        try:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
            membership = socket.inet_aton("224.0.0.251") + socket.inet_aton("0.0.0.0")
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, membership)
            if source:
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(str(source)))
        except OSError:
            pass
        sock.sendto(packet, ("224.0.0.251", 5353))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            sock.settimeout(max(0.05, deadline - time.monotonic()))
            try:
                data, _peer = sock.recvfrom(4096)
            except socket.timeout:
                break
            name = _ptr_from_mdns(data, query_id)
            if name:
                return name
    except OSError:
        return ""
    finally:
        sock.close()
    return ""


def mac_table():
    if sys.platform == "win32":
        return _windows_mac_table()
    table = {}
    completed = subprocess.run(["ip", "neigh", "show"], text=True, capture_output=True)
    for line in completed.stdout.splitlines():
        parts = line.split()
        if len(parts) < 5 or "lladdr" not in parts:
            continue
        ip = parts[0]
        mac = parts[parts.index("lladdr") + 1]
        table[ip] = mac
    return table


MAX_SWEEP = 1024


def sweep_count(network):
    if network.prefixlen > 31:
        return 0
    if network.prefixlen == 31:
        return network.num_addresses
    return network.num_addresses - 2


def discover_hosts(progress=None):
    _me, network = local_network()
    total = sweep_count(network)
    if total > MAX_SWEEP:
        raise ValueError(
            f"A rede {network} tem {total} endereços. A varredura aceita no máximo {MAX_SWEEP}."
        )
    hosts = [str(ip) for ip in network.hosts()]
    total = len(hosts)
    alive = []
    done = 0
    if progress is not None:
        progress(done, total, "busca")
    with ThreadPoolExecutor(max_workers=48) as pool:
        futures = {pool.submit(ping_once, host): host for host in hosts}
        for future in as_completed(futures):
            try:
                answered, delay = future.result()
            except Exception:
                answered, delay = False, None
            if answered:
                alive.append((futures[future], seen_now(), delay))
            done += 1
            if progress is not None:
                progress(done, total, "busca")
    macs = mac_table()
    ordered = sorted(alive, key=lambda item: ipaddress.ip_address(item[0]))

    def host_names(host):
        return lookup_name(host), announced_name(host, source=_me)

    found = {}
    if ordered:
        with ThreadPoolExecutor(max_workers=16) as pool:
            futures = {
                pool.submit(host_names, host): (host, seen, delay)
                for host, seen, delay in ordered
            }
            done = 0
            for future in as_completed(futures):
                host, seen, delay = futures[future]
                try:
                    name, announced = future.result()
                except Exception:
                    name, announced = "", ""
                found[host] = (name, announced, seen, delay)
                done += 1
                if progress is not None:
                    progress(done, len(ordered), "nomes")
    rows = []
    for host, seen, delay in ordered:
        name, announced, seen, delay = found.get(host, ("", "", seen, delay))
        rows.append((host, name, announced, macs.get(host, ""), seen, delay))
    return rows


def port_open(address, port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.4)
    try:
        return sock.connect_ex((str(address), port)) == 0
    except OSError:
        return False
    finally:
        sock.close()


def probe_ports(address, ports):
    found = {}
    with ThreadPoolExecutor(max_workers=24) as pool:
        futures = {pool.submit(port_open, address, port): port for port in ports}
        for future in as_completed(futures):
            port = futures[future]
            try:
                found[port] = bool(future.result())
            except Exception:
                found[port] = False
    return found


def scan_ports(address):
    found = probe_ports(address, [item[0] for item in PORTS])
    findings = [port_row(address, port, True) for port, open_ in found.items() if open_]
    findings.sort(key=lambda row: int(row[1]))
    return findings


def parse_port(text):
    text = text.strip()
    if not text.isdigit():
        return None
    port = int(text)
    if 1 <= port <= 65535:
        return port
    return None


def port_exposure(port):
    for number, service, risk, note in PORTS:
        if number == port:
            return service, risk, note
    return (
        "Não identificado",
        "Médio",
        "Serviço não identificado. A porta responde na rede.",
    )


def port_row(address, port, open_):
    service, risk, note = port_exposure(port)
    if open_:
        return (str(address), str(port), "Aberta", service, risk, note)
    return (str(address), str(port), "Fechada", service, "—", "Sem resposta.")


def scan_one_port(address, port):
    return port_row(address, port, port_open(address, port))


def port_history_path():
    return Path.home() / ".config" / "madutils" / "portas.json"


def load_port_history(path=None):
    path = port_history_path() if path is None else Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    hosts = {}
    for key, value in raw.items():
        try:
            address = str(ipaddress.ip_address(str(key).strip()))
        except ValueError:
            continue
        if not isinstance(value, dict):
            continue
        ports = {}
        for port_key, open_ in value.items():
            port = parse_port(str(port_key).strip())
            if port is None or not isinstance(open_, bool):
                continue
            ports[port] = open_
        if ports:
            hosts[address] = ports
    return hosts


def save_port_history(history, path=None):
    path = port_history_path() if path is None else Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = {}
    for host in sorted(history, key=ipaddress.ip_address):
        ordered[host] = {
            str(port): bool(history[host][port])
            for port in sorted(history[host])
        }
    path.write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def merge_port_history(previous, observations):
    merged = {host: dict(ports) for host, ports in previous.items()}
    for host, ports in observations.items():
        address = str(ipaddress.ip_address(str(host).strip()))
        slot = merged.setdefault(address, {})
        for port, open_ in ports.items():
            slot[int(port)] = bool(open_)
    return merged


def classify_ports(observations, previous, show_closed):
    rows = []
    for host in sorted(observations, key=ipaddress.ip_address):
        prior = previous.get(host, {})
        for port in sorted(observations[host]):
            open_ = bool(observations[host][port])
            was = prior.get(int(port))
            if was is None:
                change = "—"
            elif was and not open_:
                change = "Fechou"
            elif open_ and not was:
                change = "Abriu"
            else:
                change = "—"
            if not (open_ or show_closed or change == "Fechou"):
                continue
            address, number, state, service, risk, note = port_row(host, port, open_)
            rows.append((address, number, state, change, service, risk, note))
    return rows


def port_phrase(address, port, nicknames):
    alias = nicknames.get(address, "")
    who = f"{alias} ({address})" if alias else address
    return f"{who} porta {port}"


def _port_change_names(rows, nicknames):
    opened = []
    closed = []
    for address, port, _state, change, *_rest in rows:
        phrase = port_phrase(address, port, nicknames)
        if change == "Abriu":
            opened.append(phrase)
        elif change == "Fechou":
            closed.append(phrase)
    return opened, closed


def port_change_notice(rows, nicknames):
    opened, closed = _port_change_names(rows, nicknames)
    parts = []
    if opened:
        parts.append(f"Abriu: {_name_list(opened)}.")
    if closed:
        parts.append(f"Fechou: {_name_list(closed)}.")
    return " ".join(parts)


def port_change_notice_markup(rows, nicknames):
    opened, closed = _port_change_names(rows, nicknames)
    parts = []
    if opened:
        parts.append(situation_markup(f"Abriu: {_name_list(opened)}.", "#1B7F4E"))
    if closed:
        parts.append(situation_markup(f"Fechou: {_name_list(closed)}.", "#C0392B"))
    return " ".join(parts)


_PING_STATS = re.compile(
    r"(?P<sent>\d+)\s+(?:packets transmitted|pacotes transmitidos),\s+"
    r"(?P<received>\d+)\s+(?:received|recebidos),"
    r"(?:\s+\+\d+\s+(?:errors|erros),)?"
    r"\s+(?P<loss>\d+(?:[.,]\d+)?)%",
    re.IGNORECASE,
)
_PING_RTT = re.compile(
    r"=\s*(?P<min>\d+(?:[.,]\d+)?)/(?P<avg>\d+(?:[.,]\d+)?)/(?P<max>\d+(?:[.,]\d+)?)/"
)
_PING_TIME = re.compile(r"\b(?:time|tempo)[=<](?P<ms>\d+(?:[.,]\d+)?)\s*ms", re.IGNORECASE)
_PING_WIN = re.compile(
    r"(?:Sent|Enviados)\s*=\s*(?P<sent>\d+).{0,120}?"
    r"(?:Received|Recebidos)\s*=\s*(?P<received>\d+)",
    re.IGNORECASE | re.DOTALL,
)
_PING_WIN_RTT = re.compile(
    r"(?:Minimum|M[ií]nimo)\s*=\s*(?P<min>\d+(?:[.,]\d+)?)\s*ms"
    r".{0,80}?"
    r"(?:Maximum|M[aá]ximo)\s*=\s*(?P<max>\d+(?:[.,]\d+)?)\s*ms"
    r".{0,80}?"
    r"(?:Average|M[eé]dia)\s*=\s*(?P<avg>\d+(?:[.,]\d+)?)\s*ms",
    re.IGNORECASE | re.DOTALL,
)


def _ping_number(text):
    return float(text.replace(",", "."))


def _ping_ms(value):
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def ping_summary(report, sent_default=4):
    """Uma linha em português com perda e tempo mínimo, médio e máximo."""
    stats = _PING_STATS.search(report or "")
    windows = None if stats else _PING_WIN.search(report or "")
    times = [_ping_number(match.group("ms")) for match in _PING_TIME.finditer(report or "")]
    if stats:
        sent = int(stats.group("sent"))
        received = int(stats.group("received"))
        loss = _ping_number(stats.group("loss"))
    elif windows:
        sent = int(windows.group("sent"))
        received = int(windows.group("received"))
        loss = (100.0 * (sent - received) / sent) if sent else 100.0
    elif times or "icmp_seq" in (report or ""):
        received = len(times)
        sent = sent_default
        loss = (100.0 * (sent - received) / sent) if sent else 100.0
    else:
        return ""
    rtt = _PING_RTT.search(report or "")
    windows_rtt = _PING_WIN_RTT.search(report or "")
    if rtt and received:
        minimum = _ping_number(rtt.group("min"))
        average = _ping_number(rtt.group("avg"))
        maximum = _ping_number(rtt.group("max"))
    elif windows_rtt and received:
        minimum = _ping_number(windows_rtt.group("min"))
        average = _ping_number(windows_rtt.group("avg"))
        maximum = _ping_number(windows_rtt.group("max"))
    elif times and received:
        minimum = min(times)
        maximum = max(times)
        average = sum(times) / len(times)
    else:
        minimum = None
    loss_text = f"{loss:g}".replace(".", ",")
    line = f"Leitura: {received} de {sent}, perda {loss_text}%."
    if minimum is None:
        return f"{line} Sem resposta."
    return (
        f"{line} Mínimo {_ping_ms(minimum)} ms, "
        f"médio {_ping_ms(average)} ms, máximo {_ping_ms(maximum)} ms."
    )


def ping_report(address):
    completed = _run(
        ping_command(4, 1, address),
        text=True,
        capture_output=True,
        timeout=12,
    )
    text = ((completed.stdout or "") + (completed.stderr or "")).strip()
    if not text:
        return "O ping não retornou saída."
    summary = ping_summary(text)
    if summary:
        return f"{text}\n\n{summary}"
    return text


EXPOSURE_COLOR = {
    "Alto": "#C0392B",
    "Médio": "#e2b15a",
    "Baixo": "#1B7F4E",
}


def paint_port_state(_column, cell, model, iterator, _data):
    label = model.get_value(iterator, 2)
    cell.set_property("markup", situation_markup(label, PORT_STATE_COLOR.get(label, "#8b97a6")))


def paint_port_change(_column, cell, model, iterator, _data):
    label = model.get_value(iterator, 3)
    cell.set_property("markup", situation_markup(label, PORT_CHANGE_COLOR.get(label, "#8b97a6")))


def paint_exposure(_column, cell, model, iterator, _data):
    label = model.get_value(iterator, 5)
    cell.set_property("markup", situation_markup(label, EXPOSURE_COLOR.get(label, "#8b97a6")))


STYLE = """
window#madutils {
    background-color: #12171c;
    color: #e8eef4;
}
window#madutils .rule {
    background-color: #e2b15a;
}
window#madutils .reading {
    color: #c5d0da;
}
window#madutils .version {
    color: #e2b15a;
    font-size: 13px;
    font-weight: 700;
}
window#madutils .field-label {
    color: #8b97a6;
}
window#madutils .chip {
    background-color: #1c242c;
    border: 1px solid #31404d;
    border-radius: 999px;
    padding: 5px 12px;
}
window#madutils .chip-name {
    color: #8b97a6;
    font-size: 11px;
}
window#madutils .chip-value {
    color: #f4f7fa;
    font-family: monospace;
    font-size: 12px;
}
window#madutils .chip.wait .chip-value {
    color: #e2b15a;
}
window#madutils .chip.ok {
    border-color: #1b7f4e;
}
window#madutils .chip.ok .chip-value {
    color: #3dbe86;
}
window#madutils .chip.bad {
    border-color: #c0392b;
}
window#madutils .chip.bad .chip-value {
    color: #ef7a70;
}
window#madutils flowbox,
window#madutils flowboxchild {
    background-color: transparent;
    border: none;
    padding: 0;
}
window#madutils notebook,
window#madutils notebook > header,
window#madutils notebook > stack {
    background-color: transparent;
    border: none;
    box-shadow: none;
}
window#madutils notebook > header > tabs > tab {
    background-color: transparent;
    background-image: none;
    border: none;
    border-bottom: 2px solid transparent;
    box-shadow: none;
    color: #8b97a6;
    padding: 8px 2px;
    margin: 0 18px 0 0;
}
window#madutils notebook > header > tabs > tab:checked {
    color: #f4f7fa;
    border-bottom-color: #e2b15a;
}
window#madutils notebook > header > tabs > tab:hover {
    color: #f4f7fa;
}
window#madutils button {
    background-image: none;
    background-color: #24303a;
    color: #e8eef4;
    border: 1px solid #33404d;
    border-radius: 8px;
    box-shadow: none;
    padding: 7px 14px;
}
window#madutils button:hover {
    background-color: #2d3b48;
}
window#madutils button.action {
    background-color: #e2b15a;
    color: #1c1408;
    border-color: #e2b15a;
}
window#madutils button.action:hover {
    background-color: #efc56e;
}
window#madutils button:disabled {
    background-color: #1c242c;
    color: #6e7b88;
    border-color: #2a3540;
}
window#madutils entry {
    background-color: #1a2129;
    color: #e8eef4;
    border: 1px solid #33404d;
    border-radius: 8px;
    box-shadow: none;
    padding: 7px 10px;
    caret-color: #e2b15a;
}
window#madutils entry:focus {
    border-color: #e2b15a;
}
window#madutils entry placeholder {
    color: #6e7b88;
}
window#madutils .sheet {
    border: 1px solid #2c3844;
    border-radius: 10px;
    background-color: #161c23;
}
window#madutils treeview.view {
    background-color: #161c23;
    color: #e8eef4;
    font-family: monospace;
}
window#madutils treeview.view:selected,
window#madutils treeview.view:selected:focus {
    background-color: #2a3846;
    color: #f4f7fa;
}
window#madutils treeview.view header button {
    background-image: none;
    background-color: #1c242c;
    color: #8b97a6;
    border: none;
    border-bottom: 1px solid #2c3844;
    box-shadow: none;
    padding: 8px 10px;
    font-weight: 600;
}
window#madutils textview,
window#madutils textview text {
    background-color: #10151a;
    color: #d7e0e8;
}
window#madutils scrollbar slider {
    background-color: #3a4856;
    border-radius: 6px;
    min-width: 8px;
    min-height: 8px;
}
"""

_STYLE_READY = False


def install_style():
    global _STYLE_READY
    if _STYLE_READY:
        return
    provider = Gtk.CssProvider()
    provider.load_from_data(STYLE.encode())
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(),
        provider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
    )
    _STYLE_READY = True


def mark(widget, *names):
    context = widget.get_style_context()
    for name in names:
        context.add_class(name)
    return widget


class MadUtils(Gtk.Window):
    def __init__(self):
        super().__init__(title=f"MadUtils {VERSION}")
        install_style()
        self.set_name("madutils")
        mark(self, "madutils")
        self.set_icon_name("network-wired")
        self.set_default_size(1420, 700)
        self.set_border_width(20)
        self.busy = False
        self.assets_ready = False
        self.ports_ready = False
        self.nicknames = load_nicknames()
        try:
            self.address, self.network = local_network()
        except Exception as error:
            self.address, self.network = None, None
            self.network_error = str(error)
        else:
            self.network_error = ""

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.add(root)
        self.header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.pack_start(self.header, False, False, 0)
        heading = Gtk.Box(spacing=12)
        title = Gtk.Label(xalign=0)
        title.set_markup('<span weight="bold" size="xx-large" letter_spacing="1400">MADUTILS</span>')
        version = Gtk.Label(label=VERSION)
        version.set_valign(Gtk.Align.END)
        mark(version, "version")
        heading.pack_start(title, False, False, 0)
        heading.pack_start(version, False, False, 0)
        self.header.pack_start(heading, False, False, 0)
        rule = Gtk.Box()
        rule.set_size_request(42, 2)
        rule.set_halign(Gtk.Align.START)
        mark(rule, "rule")
        self.header.pack_start(rule, False, False, 0)

        self.interface, self.gateway, self.internet = "", "", None
        self.internet_chip = None
        self.internet_value = None
        if self.network is not None:
            self.interface, self.gateway = machine_link()
            self.build_facts()
        else:
            error = Gtk.Label(xalign=0)
            error.set_line_wrap(True)
            error.set_text(self.network_error)
            mark(error, "reading")
            self.header.pack_start(error, False, False, 0)
        self.refresh_header_tip()

        self.notebook = Gtk.Notebook()
        self.notebook.set_show_border(False)
        root.pack_start(self.notebook, True, True, 0)
        notebook = self.notebook
        notebook.append_page(self.build_assets(), Gtk.Label(label="Ativos"))
        notebook.append_page(self.build_ports(), Gtk.Label(label="Portas"))
        notebook.append_page(self.build_ping(), Gtk.Label(label="Ping"))
        if self.network is not None:
            threading.Thread(target=self.check_internet, daemon=True).start()

    def fact_chip(self, caption, text):
        chip = Gtk.Box(spacing=6)
        mark(chip, "chip")
        name = Gtk.Label(label=caption)
        mark(name, "chip-name")
        value = Gtk.Label(label=text)
        value.set_selectable(True)
        mark(value, "chip-value")
        chip.pack_start(name, False, False, 0)
        chip.pack_start(value, False, False, 0)
        return chip, value

    def build_facts(self):
        servers = dns_servers()
        facts = (
            ("Rede", str(self.network)),
            ("Host", str(self.address)),
            ("Interface", self.interface or "não identificada"),
            ("Gateway", self.gateway or "não identificado"),
            ("DNS", ", ".join(servers) if servers else "não encontrado"),
            ("Internet", "verificando"),
        )
        grid = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        row = None
        for index, (caption, text) in enumerate(facts):
            if index % 3 == 0:
                row = Gtk.Box(spacing=8)
                row.set_halign(Gtk.Align.START)
                grid.pack_start(row, False, False, 0)
            chip, value = self.fact_chip(caption, text)
            if caption == "Internet":
                self.internet_chip = chip
                self.internet_value = value
                mark(chip, "wait")
            row.pack_start(chip, False, False, 0)
        self.header.pack_start(grid, False, False, 0)

    def refresh_header_tip(self):
        if self.network is None:
            self.header.set_tooltip_text(self.network_error)
            return
        self.header.set_tooltip_text(
            header_line(self.network, self.address, self.interface, self.gateway, self.internet)
        )

    def check_internet(self):
        ok = this_machine_internet()
        GLib.idle_add(self.show_internet, ok)

    def show_internet(self, ok):
        self.internet = ok
        if self.internet_chip is not None:
            context = self.internet_chip.get_style_context()
            context.remove_class("wait")
            context.remove_class("ok")
            context.remove_class("bad")
            if ok:
                self.internet_value.set_text("alcançável")
                context.add_class("ok")
            else:
                self.internet_value.set_text("inalcançável")
                context.add_class("bad")
        self.refresh_header_tip()
        return False

    def sheet(self, child):
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_shadow_type(Gtk.ShadowType.NONE)
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        mark(scrolled, "sheet")
        scrolled.add(child)
        return scrolled

    def build_assets(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.asset_status = Gtk.Label(xalign=0)
        self.asset_status.set_line_wrap(True)
        self.asset_status.set_text("Varre a rede e compara com a leitura anterior.")
        mark(self.asset_status, "reading")
        box.pack_start(self.asset_status, False, False, 0)
        self.asset_notice = Gtk.Label(xalign=0)
        self.asset_notice.set_line_wrap(True)
        self.asset_notice.set_no_show_all(True)
        self.asset_notice_text = ""
        mark(self.asset_notice, "notice")
        box.pack_start(self.asset_notice, False, False, 0)
        actions = Gtk.Box(spacing=8)
        self.asset_button = Gtk.Button(label="Varrer a rede")
        mark(self.asset_button, "action")
        self.asset_button.connect("clicked", self.on_discover)
        actions.pack_start(self.asset_button, False, False, 0)
        self.asset_copy = Gtk.Button(label="Copiar leitura")
        self.asset_copy.connect("clicked", self.on_copy_assets)
        actions.pack_start(self.asset_copy, False, False, 0)
        self.asset_save = Gtk.Button(label="Gravar leitura")
        self.asset_save.connect("clicked", self.on_save_assets)
        actions.pack_start(self.asset_save, False, False, 0)
        actions.pack_start(mark(Gtk.Label(label="Mostrar"), "field-label"), False, False, 0)
        self.asset_show = Gtk.ComboBoxText()
        for mode, label in ASSET_FILTERS:
            self.asset_show.append(mode, label)
        self.asset_filter_mode = "todos"
        self.asset_show.set_active_id("todos")
        self.asset_show.connect("changed", self.on_asset_filter)
        actions.pack_start(self.asset_show, False, False, 0)
        box.pack_start(actions, False, False, 0)
        nick_row = Gtk.Box(spacing=8)
        nick_row.pack_start(mark(Gtk.Label(label="Rótulo"), "field-label"), False, False, 0)
        self.nickname_entry = Gtk.Entry()
        self.nickname_entry.set_placeholder_text("Rótulo deste endereço")
        self.nickname_entry.connect("activate", self.on_save_nickname)
        nick_row.pack_start(self.nickname_entry, True, True, 0)
        self.nickname_button = Gtk.Button(label="Gravar rótulo")
        self.nickname_button.connect("clicked", self.on_save_nickname)
        nick_row.pack_start(self.nickname_button, False, False, 0)
        self.nickname_export = Gtk.Button(label="Exportar rótulos")
        self.nickname_export.connect("clicked", self.on_export_nicknames)
        nick_row.pack_start(self.nickname_export, False, False, 0)
        self.nickname_import = Gtk.Button(label="Importar rótulos")
        self.nickname_import.connect("clicked", self.on_import_nicknames)
        nick_row.pack_start(self.nickname_import, False, False, 0)
        box.pack_start(nick_row, False, False, 0)
        self.assets = Gtk.ListStore(str, str, str, str, str, str, str, str, str)
        self.asset_filter = self.assets.filter_new()
        self.asset_filter.set_visible_func(self.asset_visible_row)
        view = Gtk.TreeView(model=self.asset_filter)
        self.asset_view = view
        view.set_enable_search(False)
        for index, heading in enumerate(ASSET_COLUMNS):
            renderer = Gtk.CellRendererText()
            renderer.set_padding(10, 8)
            if index == 0:
                column = Gtk.TreeViewColumn(heading, renderer)
                column.set_cell_data_func(renderer, paint_address, self)
            elif index == 1:
                column = Gtk.TreeViewColumn(heading, renderer)
                column.set_cell_data_func(renderer, paint_situation)
            else:
                column = Gtk.TreeViewColumn(heading, renderer, text=index)
            column.set_expand(True)
            view.append_column(column)
        view.get_selection().connect("changed", self.on_asset_selected)
        view.connect("row-activated", self.on_asset_activated)
        box.pack_start(self.sheet(view), True, True, 0)
        return box

    def build_ports(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.port_status = Gtk.Label(xalign=0)
        self.port_status.set_line_wrap(True)
        self.port_status.set_text("A lista comum permanece. O campo Porta examina um número só. O serviço não é acessado.")
        mark(self.port_status, "reading")
        box.pack_start(self.port_status, False, False, 0)
        self.port_notice = Gtk.Label(xalign=0)
        self.port_notice.set_line_wrap(True)
        self.port_notice.set_no_show_all(True)
        self.port_notice_text = ""
        mark(self.port_notice, "notice")
        box.pack_start(self.port_notice, False, False, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(mark(Gtk.Label(label="Endereço"), "field-label"), False, False, 0)
        self.port_ip = Gtk.Entry()
        self.port_ip.set_placeholder_text("Em branco, usa a última varredura")
        row.pack_start(self.port_ip, True, True, 0)
        self.port_button = Gtk.Button(label="Examinar portas")
        mark(self.port_button, "action")
        self.port_button.connect("clicked", self.on_scan_ports)
        row.pack_start(self.port_button, False, False, 0)
        box.pack_start(row, False, False, 0)
        extra = Gtk.Box(spacing=8)
        extra.pack_start(mark(Gtk.Label(label="Porta"), "field-label"), False, False, 0)
        self.port_one = Gtk.Entry()
        self.port_one.set_width_chars(8)
        self.port_one.set_placeholder_text("1–65535")
        self.port_one.connect("activate", self.on_scan_one_port)
        extra.pack_start(self.port_one, False, False, 0)
        self.port_one_button = Gtk.Button(label="Examinar porta")
        mark(self.port_one_button, "action")
        self.port_one_button.connect("clicked", self.on_scan_one_port)
        extra.pack_start(self.port_one_button, False, False, 0)
        self.port_copy = Gtk.Button(label="Copiar leitura")
        self.port_copy.connect("clicked", self.on_copy_ports)
        extra.pack_start(self.port_copy, False, False, 0)
        self.port_save = Gtk.Button(label="Gravar leitura")
        self.port_save.connect("clicked", self.on_save_ports)
        extra.pack_start(self.port_save, False, False, 0)
        box.pack_start(extra, False, False, 0)
        self.port_alias = Gtk.Label(xalign=0)
        self.port_alias.set_no_show_all(True)
        mark(self.port_alias, "reading")
        self.port_ip.connect("changed", self.on_port_address_changed)
        box.pack_start(self.port_alias, False, False, 0)
        self.findings = Gtk.ListStore(str, str, str, str, str, str, str)
        view = Gtk.TreeView(model=self.findings)
        view.set_enable_search(False)
        for index, heading in enumerate(PORT_COLUMNS):
            renderer = Gtk.CellRendererText()
            renderer.set_padding(10, 8)
            if index == 2:
                column = Gtk.TreeViewColumn(heading, renderer)
                column.set_cell_data_func(renderer, paint_port_state)
            elif index == 3:
                column = Gtk.TreeViewColumn(heading, renderer)
                column.set_cell_data_func(renderer, paint_port_change)
            elif index == 5:
                column = Gtk.TreeViewColumn(heading, renderer)
                column.set_cell_data_func(renderer, paint_exposure)
            else:
                column = Gtk.TreeViewColumn(heading, renderer, text=index)
            column.set_expand(index == 6)
            view.append_column(column)
        box.pack_start(self.sheet(view), True, True, 0)
        return box

    def build_ping(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        row = Gtk.Box(spacing=8)
        row.pack_start(mark(Gtk.Label(label="Endereço"), "field-label"), False, False, 0)
        self.ping_ip = Gtk.Entry()
        self.ping_ip.set_placeholder_text("Endereço ou nome. Exemplo: 1.1.1.1")
        row.pack_start(self.ping_ip, True, True, 0)
        self.ping_button = Gtk.Button(label="Medir")
        mark(self.ping_button, "action")
        self.ping_button.connect("clicked", self.on_ping)
        row.pack_start(self.ping_button, False, False, 0)
        self.ping_repeat = Gtk.Button(label="Repetir")
        self.ping_repeat.connect("clicked", self.on_ping)
        row.pack_start(self.ping_repeat, False, False, 0)
        box.pack_start(row, False, False, 0)
        self.ping_alias = Gtk.Label(xalign=0)
        self.ping_alias.set_no_show_all(True)
        mark(self.ping_alias, "reading")
        self.ping_ip.connect("changed", self.on_ping_address_changed)
        box.pack_start(self.ping_alias, False, False, 0)
        self.ping_view = Gtk.TextView()
        self.ping_view.set_editable(False)
        self.ping_view.set_monospace(True)
        self.ping_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.ping_view.set_left_margin(14)
        self.ping_view.set_right_margin(14)
        self.ping_view.set_top_margin(12)
        self.ping_view.set_bottom_margin(12)
        box.pack_start(self.sheet(self.ping_view), True, True, 0)
        return box

    def set_busy(self, busy):
        self.busy = busy
        for button in (
            self.asset_button,
            self.port_button,
            self.port_one_button,
            self.ping_button,
            self.ping_repeat,
        ):
            button.set_sensitive(not busy)

    def require_network(self, status):
        if self.network is None:
            status.set_text(self.network_error)
            return False
        if self.busy:
            return False
        return True

    def invalid_ip(self, text):
        return not in_network(text, self.network)

    def on_discover(self, _button):
        if not self.require_network(self.asset_status):
            return
        total = sweep_count(self.network)
        if total > MAX_SWEEP:
            self.asset_status.set_text(
                f"A rede {self.network} tem {total} endereços. A varredura aceita no máximo {MAX_SWEEP}."
            )
            return
        self.set_busy(True)
        self.show_change_notice([])
        self.asset_status.set_text(f"Varrendo {self.network}…")

        def progress(done, total, phase):
            GLib.idle_add(self.show_progress, done, total, phase)

        def work():
            try:
                rows = discover_hosts(progress)
                error = ""
            except Exception as exc:
                rows, error = [], str(exc)
            GLib.idle_add(self.show_assets, rows, error)

        threading.Thread(target=work, daemon=True).start()

    def show_progress(self, done, total, phase):
        if phase == "nomes":
            self.asset_status.set_text(f"Resolvendo nomes… {done} de {total}.")
        else:
            self.asset_status.set_text(f"Varrendo {self.network}… {done} de {total}.")
        return False

    def show_assets(self, rows, error):
        self.set_busy(False)
        self.assets.clear()
        if error:
            self.assets_ready = False
            self.show_change_notice([])
            self.asset_status.set_text(error)
            return False
        previous = load_previous_scan()
        compared = compare_scans(rows, previous)
        for host, situation, name, announced, mac, seen, delay, color in compared:
            self.assets.append(
                (
                    host,
                    situation,
                    seen,
                    delay,
                    self.nicknames.get(host, ""),
                    name,
                    announced,
                    mac,
                    color,
                )
            )
        self.assets_ready = True
        self.asset_status.set_markup(scan_summary_markup(compared, previous is None))
        self.show_change_notice(compared, previous)
        try:
            save_previous_scan(rows)
        except OSError as error:
            self.asset_status.set_text(str(error))
            return False
        return False

    def show_change_notice(self, compared, previous=None):
        notice = change_notice(compared, self.nicknames, previous)
        self.asset_notice_text = notice
        if not notice:
            self.asset_notice.set_text("")
            self.asset_notice.set_visible(False)
            return
        self.asset_notice.set_markup(change_notice_markup(compared, self.nicknames, previous))
        self.asset_notice.set_visible(True)

    def asset_visible_row(self, model, iterator, _data):
        return asset_visible(
            model.get_value(iterator, 1),
            model.get_value(iterator, 4),
            self.asset_filter_mode,
        )

    def on_asset_filter(self, combo):
        self.asset_filter_mode = combo.get_active_id() or "todos"
        self.asset_filter.refilter()

    def selected_asset_ip(self):
        model, iterator = self.asset_view.get_selection().get_selected()
        if iterator is None:
            return None
        return model[iterator][0]

    def on_asset_selected(self, _selection):
        ip = self.selected_asset_ip()
        if ip is None:
            return
        self.nickname_entry.set_text(self.nicknames.get(ip, ""))

    def alias_text(self, address):
        alias = self.nicknames.get(address.strip(), "")
        if not alias:
            return ""
        return f"Rótulo: {alias}"

    def where_phrase(self, targets):
        if len(targets) == 1:
            alias = self.nicknames.get(targets[0], "")
            if alias:
                return f"{alias} ({targets[0]})"
            return targets[0]
        return f"{len(targets)} endereços"

    def on_port_address_changed(self, _entry):
        text = self.alias_text(self.port_ip.get_text())
        self.port_alias.set_text(text)
        self.port_alias.set_visible(bool(text))

    def on_ping_address_changed(self, _entry):
        text = self.alias_text(self.ping_ip.get_text())
        self.ping_alias.set_text(text)
        self.ping_alias.set_visible(bool(text))

    def on_save_nickname(self, _widget):
        ip = self.selected_asset_ip()
        if ip is None:
            self.asset_status.set_text("Selecione um endereço para gravar o rótulo.")
            return
        name = clean_nickname(self.nickname_entry.get_text())
        typed = self.nickname_entry.get_text().strip()
        if typed and not name:
            self.asset_status.set_text("Use até 40 letras, números, espaços ou hífen.")
            return
        if name:
            self.nicknames[ip] = name
        else:
            self.nicknames.pop(ip, None)
        try:
            save_nicknames(self.nicknames)
        except OSError as error:
            self.asset_status.set_text(str(error))
            return
        self.nickname_entry.set_text(name)
        for row in self.assets:
            if row[0] == ip:
                row[4] = name
        self.asset_filter.refilter()
        self.on_port_address_changed(self.port_ip)
        self.on_ping_address_changed(self.ping_ip)
        if name:
            self.asset_status.set_text(f"Rótulo de {ip}: {name}.")
        else:
            self.asset_status.set_text(f"Rótulo retirado de {ip}.")

    def refresh_nickname_views(self):
        for row in self.assets:
            row[4] = self.nicknames.get(row[0], "")
        self.asset_filter.refilter()
        selected = self.selected_asset_ip()
        if selected:
            self.nickname_entry.set_text(self.nicknames.get(selected, ""))
        self.on_port_address_changed(self.port_ip)
        self.on_ping_address_changed(self.ping_ip)

    def export_nicknames_file(self, path):
        save_nicknames(self.nicknames, path)

    def import_nicknames_file(self, path):
        loaded = load_nicknames(path)
        if not loaded:
            self.asset_status.set_text("Esse arquivo não tem rótulos.")
            return 0
        merged = merge_nicknames(self.nicknames, loaded)
        save_nicknames(merged)
        self.nicknames = merged
        self.refresh_nickname_views()
        self.asset_status.set_text(nickname_import_message(len(loaded)))
        return len(loaded)

    def on_export_nicknames(self, _button):
        if not self.nicknames:
            self.asset_status.set_text("Não há rótulos para exportar.")
            return
        filename = self.choose_file(
            "Exportar rótulos",
            nicknames_filename(),
            True,
            "*.json",
            "JSON",
        )
        if not filename:
            return
        try:
            self.export_nicknames_file(filename)
        except OSError as error:
            self.asset_status.set_text(str(error))
            return
        self.flash_label(self.nickname_export, "Exportados", "Exportar rótulos")

    def on_import_nicknames(self, _button):
        filename = self.choose_file("Importar rótulos", "", False, "*.json", "JSON")
        if not filename:
            return
        try:
            count = self.import_nicknames_file(filename)
        except OSError as error:
            self.asset_status.set_text(str(error))
            return
        if count:
            self.flash_label(self.nickname_import, "Importados", "Importar rótulos")

    def on_asset_activated(self, _view, path, _column):
        ip = self.asset_view.get_model()[path][0]
        self.port_ip.set_text(ip)
        self.ping_ip.set_text(ip)
        self.nickname_entry.set_text(self.nicknames.get(ip, ""))

    def targets_for_ports(self):
        typed = self.port_ip.get_text().strip()
        if typed:
            if self.invalid_ip(typed):
                raise ValueError(f"{typed} está fora da rede {self.network}.")
            return [typed]
        found = [
            self.assets[row][0]
            for row in range(len(self.assets))
            if self.assets[row][1] != "Ausente"
        ]
        if not found:
            raise ValueError("Faça uma varredura ou informe um endereço da rede.")
        return found

    def on_scan_ports(self, _button):
        if not self.require_network(self.port_status):
            return
        try:
            targets = self.targets_for_ports()
        except ValueError as error:
            self.port_status.set_text(str(error))
            return
        self.set_busy(True)
        self.show_port_notice([])
        self.port_status.set_text(f"Examinando portas em {self.where_phrase(targets)}…")
        catalog = [item[0] for item in PORTS]

        def work():
            observations = {}
            try:
                for target in targets:
                    observations[target] = probe_ports(target, catalog)
                error = ""
            except Exception as exc:
                observations, error = {}, str(exc)
            GLib.idle_add(self.show_ports, observations, error, False)

        threading.Thread(target=work, daemon=True).start()

    def on_scan_one_port(self, _button):
        if not self.require_network(self.port_status):
            return
        port = parse_port(self.port_one.get_text())
        if port is None:
            self.port_status.set_text("Informe uma porta de 1 a 65535.")
            return
        try:
            targets = self.targets_for_ports()
        except ValueError as error:
            self.port_status.set_text(str(error))
            return
        self.set_busy(True)
        self.show_port_notice([])
        self.port_status.set_text(f"Examinando a porta {port} em {self.where_phrase(targets)}…")

        def work():
            observations = {}
            try:
                for target in targets:
                    observations[target] = probe_ports(target, [port])
                error = ""
            except Exception as exc:
                observations, error = {}, str(exc)
            GLib.idle_add(self.show_ports, observations, error, True)

        threading.Thread(target=work, daemon=True).start()

    def show_ports(self, observations, error, show_closed=False):
        self.set_busy(False)
        self.findings.clear()
        if error:
            self.ports_ready = False
            self.show_port_notice([])
            self.port_status.set_text(error)
            return False
        previous = load_port_history()
        rows = classify_ports(observations, previous, show_closed)
        for row in rows:
            self.findings.append(row)
        self.ports_ready = True
        self.port_status.set_text("")
        self.show_port_notice(rows)
        try:
            save_port_history(merge_port_history(previous, observations))
        except OSError as error:
            self.port_status.set_text(str(error))
            return False
        return False

    def show_port_notice(self, rows):
        notice = port_change_notice(rows, self.nicknames)
        self.port_notice_text = notice
        if not notice:
            self.port_notice.set_text("")
            self.port_notice.set_visible(False)
            return
        self.port_notice.set_markup(port_change_notice_markup(rows, self.nicknames))
        self.port_notice.set_visible(True)

    def copy_result(self, button, status, text):
        if not text:
            status.set_text("Não há leitura para copiar.")
            return
        try:
            clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clipboard.set_text(text, -1)
            clipboard.store()
        except Exception as error:
            status.set_text(str(error))
            return
        self.flash_copied(button)

    def flash_label(self, button, temporary, restore):
        previous = getattr(button, "_flash_id", None)
        if previous:
            GLib.source_remove(previous)
        button.set_label(temporary)

        def back():
            button.set_label(restore)
            button._flash_id = None
            return False

        button._flash_id = GLib.timeout_add(1500, back)

    def flash_copied(self, button):
        self.flash_label(button, "Copiada", "Copiar leitura")

    def asset_reading(self):
        if not self.assets_ready:
            return ""
        rows = [tuple(self.assets[index][:8]) for index in range(len(self.assets))]
        summary = self.asset_status.get_text()
        if self.asset_notice_text:
            summary = f"{summary}\n{self.asset_notice_text}"
        return result_text(summary, ASSET_COLUMNS, rows)

    def port_reading(self):
        if not self.ports_ready:
            return ""
        rows = [tuple(self.findings[index]) for index in range(len(self.findings))]
        summary = self.port_status.get_text()
        if self.port_notice_text:
            summary = f"{summary}\n{self.port_notice_text}" if summary else self.port_notice_text
        return result_text(summary, PORT_COLUMNS, rows)

    def on_copy_assets(self, _button):
        text = self.asset_reading()
        if not text:
            self.asset_status.set_text("Não há leitura para copiar.")
            return
        self.copy_result(self.asset_copy, self.asset_status, text)

    def on_copy_ports(self, _button):
        text = self.port_reading()
        if not text:
            self.port_status.set_text("Não há leitura para copiar.")
            return
        self.copy_result(self.port_copy, self.port_status, text)

    def choose_file(self, title, suggested, save, pattern, pattern_name):
        dialog = Gtk.FileChooserDialog(
            title=title,
            parent=self,
            action=Gtk.FileChooserAction.SAVE if save else Gtk.FileChooserAction.OPEN,
        )
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dialog.add_button("Gravar" if save else "Abrir", Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        if save:
            dialog.set_do_overwrite_confirmation(True)
            dialog.set_current_name(suggested)
        named = Gtk.FileFilter()
        named.set_name(pattern_name)
        named.add_pattern(pattern)
        dialog.add_filter(named)
        any_filter = Gtk.FileFilter()
        any_filter.set_name("Todos os arquivos")
        any_filter.add_pattern("*")
        dialog.add_filter(any_filter)
        response = dialog.run()
        filename = dialog.get_filename() if response == Gtk.ResponseType.ACCEPT else ""
        dialog.destroy()
        return filename

    def choose_reading_path(self, suggested):
        return self.choose_file("Gravar leitura", suggested, True, "*.txt", "Texto")

    def save_reading(self, button, status, text, suggested):
        filename = self.choose_reading_path(suggested)
        if not filename:
            return
        try:
            write_reading(filename, text)
        except OSError as error:
            status.set_text(str(error))
            return
        self.flash_label(button, "Gravada", "Gravar leitura")

    def on_save_assets(self, _button):
        text = self.asset_reading()
        if not text:
            self.asset_status.set_text("Não há leitura para gravar.")
            return
        self.save_reading(self.asset_save, self.asset_status, text, reading_filename("ativos"))

    def on_save_ports(self, _button):
        text = self.port_reading()
        if not text:
            self.port_status.set_text("Não há leitura para gravar.")
            return
        self.save_reading(self.port_save, self.port_status, text, reading_filename("portas"))

    def on_ping(self, _button):
        if self.busy:
            return
        target = self.ping_ip.get_text().strip()
        if ping_destination(target) is None:
            self.set_ping("Informe um endereço ou um nome.")
            return
        self.set_busy(True)
        alias = self.nicknames.get(target, "")
        shown = f"{alias} ({target})" if alias else target
        self.set_ping(f"Medindo {shown}…")

        def work():
            try:
                report = ping_report(target)
            except Exception as exc:
                report = str(exc)
            GLib.idle_add(self.finish_ping, report)

        threading.Thread(target=work, daemon=True).start()

    def set_ping(self, text):
        buffer = self.ping_view.get_buffer()
        buffer.set_text(text)

    def finish_ping(self, report):
        self.set_busy(False)
        self.set_ping(report)
        return False


def main():
    window = MadUtils()
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
