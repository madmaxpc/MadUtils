#!/usr/bin/env python3
"""MadUtils: inventário e portas da rede local, e ping para qualquer endereço."""

import ipaddress
import json
import socket
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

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


def local_network():
    raw = subprocess.check_output(["ip", "-4", "-j", "addr", "show", "scope", "global"], text=True)
    data = json.loads(raw)
    for iface in data:
        for info in iface.get("addr_info", []):
            if info.get("family") == "inet":
                address = ipaddress.ip_address(info["local"])
                network = ipaddress.ip_network(f"{info['local']}/{info['prefixlen']}", strict=False)
                return address, network
    raise RuntimeError("Não encontrei um endereço IPv4 nesta máquina.")


def dns_servers():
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
        return "Servidor DNS: não encontrado."
    title = "Servidor DNS" if len(servers) == 1 else "Servidores DNS"
    return f"{title}: {', '.join(servers)}."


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


def ping_once(address):
    completed = subprocess.run(
        ["ping", "-c", "1", "-W", "1", str(address)],
        text=True,
        capture_output=True,
    )
    return completed.returncode == 0


def lookup_name(address):
    try:
        name = socket.gethostbyaddr(str(address))[0]
    except (socket.herror, socket.gaierror, OSError):
        return ""
    if name == str(address):
        return ""
    return name


def mac_table():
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


def discover_hosts():
    _me, network = local_network()
    hosts = [str(ip) for ip in network.hosts()]
    alive = []
    with ThreadPoolExecutor(max_workers=48) as pool:
        futures = {pool.submit(ping_once, host): host for host in hosts}
        for future in as_completed(futures):
            host = futures[future]
            try:
                up = future.result()
            except Exception:
                up = False
            if up:
                alive.append(host)
    macs = mac_table()
    rows = []
    for host in sorted(alive, key=ipaddress.ip_address):
        rows.append((host, lookup_name(host), macs.get(host, "")))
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


def scan_ports(address):
    findings = []
    with ThreadPoolExecutor(max_workers=24) as pool:
        futures = {pool.submit(port_open, address, port): item for item in PORTS if (port := item[0])}
        for future in as_completed(futures):
            port, service, risk, note = futures[future]
            try:
                open_ = future.result()
            except Exception:
                open_ = False
            if open_:
                findings.append((str(address), str(port), service, risk, note))
    findings.sort(key=lambda row: int(row[1]))
    return findings


def ping_report(address):
    completed = subprocess.run(
        ["ping", "-c", "4", "-W", "1", str(address)],
        text=True,
        capture_output=True,
        timeout=12,
    )
    text = (completed.stdout or "") + (completed.stderr or "")
    return text.strip() or "O ping não retornou saída."


class MadUtils(Gtk.Window):
    def __init__(self):
        super().__init__(title="MadUtils")
        self.set_default_size(760, 520)
        self.set_border_width(12)
        self.busy = False
        try:
            self.address, self.network = local_network()
        except Exception as error:
            self.address, self.network = None, None
            self.network_error = str(error)
        else:
            self.network_error = ""

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add(root)
        title = Gtk.Label(xalign=0)
        title.set_markup("<span size='x-large'><b>MadUtils</b></span>")
        root.pack_start(title, False, False, 0)
        subtitle = Gtk.Label(xalign=0)
        subtitle.set_line_wrap(True)
        if self.network is not None:
            subtitle.set_text(
                f"Rede local {self.network}. Esta máquina é {self.address}. {dns_phrase()}"
            )
        else:
            subtitle.set_text(self.network_error)
        root.pack_start(subtitle, False, False, 0)

        notebook = Gtk.Notebook()
        root.pack_start(notebook, True, True, 0)
        notebook.append_page(self.build_assets(), Gtk.Label(label="Ativos"))
        notebook.append_page(self.build_ports(), Gtk.Label(label="Portas"))
        notebook.append_page(self.build_ping(), Gtk.Label(label="Ping"))

    def build_assets(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        self.asset_status = Gtk.Label(xalign=0)
        self.asset_status.set_text("Procura computadores e outros aparelhos que respondem na rede.")
        box.pack_start(self.asset_status, False, False, 0)
        self.asset_button = Gtk.Button(label="Detectar ativos")
        self.asset_button.connect("clicked", self.on_discover)
        box.pack_start(self.asset_button, False, False, 0)
        self.assets = Gtk.ListStore(str, str, str)
        view = Gtk.TreeView(model=self.assets)
        for index, heading in enumerate(("Endereço IP", "Nome", "MAC")):
            column = Gtk.TreeViewColumn(heading, Gtk.CellRendererText(), text=index)
            column.set_expand(True)
            view.append_column(column)
        view.connect("row-activated", self.on_asset_activated)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_shadow_type(Gtk.ShadowType.IN)
        scrolled.add(view)
        box.pack_start(scrolled, True, True, 0)
        return box

    def build_ports(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        self.port_status = Gtk.Label(xalign=0)
        self.port_status.set_line_wrap(True)
        self.port_status.set_text(
            "Mostra portas abertas e o risco de ficarem acessíveis. Não invade nem corrige o serviço."
        )
        box.pack_start(self.port_status, False, False, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(Gtk.Label(label="IP"), False, False, 0)
        self.port_ip = Gtk.Entry()
        self.port_ip.set_placeholder_text("Vazio verifica os ativos já detectados")
        row.pack_start(self.port_ip, True, True, 0)
        self.port_button = Gtk.Button(label="Verificar portas")
        self.port_button.connect("clicked", self.on_scan_ports)
        row.pack_start(self.port_button, False, False, 0)
        box.pack_start(row, False, False, 0)
        self.findings = Gtk.ListStore(str, str, str, str, str)
        view = Gtk.TreeView(model=self.findings)
        for index, heading in enumerate(("IP", "Porta", "Serviço", "Risco", "Observação")):
            column = Gtk.TreeViewColumn(heading, Gtk.CellRendererText(), text=index)
            column.set_expand(index == 4)
            view.append_column(column)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_shadow_type(Gtk.ShadowType.IN)
        scrolled.add(view)
        box.pack_start(scrolled, True, True, 0)
        return box

    def build_ping(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        row = Gtk.Box(spacing=8)
        row.pack_start(Gtk.Label(label="Endereço"), False, False, 0)
        self.ping_ip = Gtk.Entry()
        self.ping_ip.set_placeholder_text("1.1.1.1 ou um nome, dentro ou fora da rede")
        row.pack_start(self.ping_ip, True, True, 0)
        self.ping_button = Gtk.Button(label="Enviar ping")
        self.ping_button.connect("clicked", self.on_ping)
        row.pack_start(self.ping_button, False, False, 0)
        box.pack_start(row, False, False, 0)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_shadow_type(Gtk.ShadowType.IN)
        self.ping_view = Gtk.TextView()
        self.ping_view.set_editable(False)
        self.ping_view.set_monospace(True)
        scrolled.add(self.ping_view)
        box.pack_start(scrolled, True, True, 0)
        return box

    def set_busy(self, busy):
        self.busy = busy
        for button in (self.asset_button, self.port_button, self.ping_button):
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
        self.set_busy(True)
        self.asset_status.set_text(f"Procurando aparelhos em {self.network}…")

        def work():
            try:
                rows = discover_hosts()
                error = ""
            except Exception as exc:
                rows, error = [], str(exc)
            GLib.idle_add(self.show_assets, rows, error)

        threading.Thread(target=work, daemon=True).start()

    def show_assets(self, rows, error):
        self.set_busy(False)
        self.assets.clear()
        if error:
            self.asset_status.set_text(error)
            return False
        for row in rows:
            self.assets.append(row)
        self.asset_status.set_text(f"{len(rows)} ativo(s) respondendo na rede.")
        return False

    def on_asset_activated(self, _view, path, _column):
        ip = self.assets[path][0]
        self.port_ip.set_text(ip)
        self.ping_ip.set_text(ip)

    def targets_for_ports(self):
        typed = self.port_ip.get_text().strip()
        if typed:
            if self.invalid_ip(typed):
                raise ValueError(f"{typed} não pertence à rede {self.network}.")
            return [typed]
        found = [self.assets[row][0] for row in range(len(self.assets))]
        if not found:
            raise ValueError("Detecte os ativos primeiro ou informe um IP da rede.")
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
        self.port_status.set_text(f"Verificando portas em {len(targets)} equipamento(s)…")

        def work():
            rows = []
            try:
                for target in targets:
                    rows.extend(scan_ports(target))
                error = ""
            except Exception as exc:
                error = str(exc)
            GLib.idle_add(self.show_ports, rows, error)

        threading.Thread(target=work, daemon=True).start()

    def show_ports(self, rows, error):
        self.set_busy(False)
        self.findings.clear()
        if error:
            self.port_status.set_text(error)
            return False
        for row in rows:
            self.findings.append(row)
        if rows:
            self.port_status.set_text(f"{len(rows)} porta(s) aberta(s).")
        else:
            self.port_status.set_text("Nenhuma das portas verificadas está aberta.")
        return False

    def on_ping(self, _button):
        if self.busy:
            return
        target = self.ping_ip.get_text().strip()
        if ping_destination(target) is None:
            self.set_ping("Informe um IP ou um nome, dentro ou fora da rede.")
            return
        self.set_busy(True)
        self.set_ping(f"Enviando ping para {target}…")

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
