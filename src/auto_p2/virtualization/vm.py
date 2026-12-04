import logging
from dataclasses import dataclass, field
from ipaddress import IPv4Address, IPv4Interface, IPv4Network
from enum import Enum
from pathlib import Path
import subprocess
from copy import deepcopy
from lxml import etree
import os

import yaml

from tempfile import TemporaryDirectory
from uuid import uuid4

from auto_p2.virtualization.images import create_overlay

logger = logging.getLogger(__name__)


class MachineRole(str, Enum):
    CLIENT = "client"
    SERVER = "server"
    ROUTER = "router"
    FIREWALL = "firewall"
    LOAD_BALANCER = "load_balancer"

@dataclass
class Route:
    destination: IPv4Network
    gateway: IPv4Address

@dataclass
class Interface:
    name: str
    network: str
    address: IPv4Interface
    routes: list[Route] = field(default_factory=list)

@dataclass
class FirewallRule:
    action: str
    protocol: str | None = None
    source: IPv4Network | None = None
    destination: IPv4Network | None = None
    port: int | None = None
    
@dataclass
class VM:
    id: str
    interfaces: list[Interface] = field(default_factory=list)

    role: MachineRole = field(init=False)
    ip_forwarding: bool = field(default=False, init=False)

    base_image: Path | None = field(default=None, init=False)
    disk_image: Path | None = field(default=None, init=False)
    xml_file: Path | None = field(default=None, init=False)
    iso_file: Path | None = field(default=None, init=False)

    def define_vm(
        self,
        base_image: Path,
        xml_template: Path,
    ) -> None:

        logger.info("Defining VM: %s", self.id)

        self.base_image = base_image.resolve()
        self.disk_image = Path(f"{self.id}.qcow2").resolve()
        self.xml_file = Path(f"{self.id}.xml").resolve()
        self.iso_file = Path(f"{self.id}-cdata.iso").resolve()

        if not self.base_image.is_file():
            raise FileNotFoundError(self.base_image)

        for file in (
            self.disk_image,
            self.xml_file,
            self.iso_file,
        ):
            if file.exists():
                raise FileExistsError(file)

        self.create_disk_image()
        self.create_cloud_init_iso()
        self.generate_xml(xml_template)

        subprocess.run(
            ["sudo", "virsh", "define", str(self.xml_file)],
            check=True,
        )

        logger.info("VM %s defined successfully", self.id)
        
    def start_vm(self) -> None:
        if self.is_active():
            logger.info("VM %s is already running.", self.id)
            return
        logger.debug("Starting VM: %s", self.id)

        subprocess.run(
            ["sudo", "virsh", "start", self.id],
            check=True,
        )

        logger.info("VM %s started successfully", self.id)

    def show_console_vm(self) -> None:
        logger.debug("Opening console for VM: %s", self.id)

        # We can open the console without interrupting the main program flow
        subprocess.Popen(
            [
                "xterm",
                "-T",
                self.id,
                "-e",
                "sudo",
                "virsh",
                "console",
                self.id,
            ]
        )

    def stop_vm(self) -> None:
        if not self.is_active():
            logger.info("VM %s is already stopped.", self.id)
            return
        
        logger.debug("Stopping VM: %s", self.id)

        subprocess.run(
            ["sudo", "virsh", "shutdown", self.id],
            check=True,
        )

        logger.info("Shutdown requested for VM %s", self.id)

    def undefine_vm(self) -> None:
        logger.debug("Undefining VM: %s", self.id)

        subprocess.run(
            ["sudo", "virsh", "undefine", self.id],
            check=True,
        )

        for file in (
            Path(f"{self.id}.qcow2"),
            Path(f"{self.id}.xml"),
            Path(f"{self.id}-cdata.iso"),
        ):
            logger.debug("Removing file: %s", file)
            file.unlink(missing_ok=True)
    
    # Monitoring -----
    
    def is_active(self) -> bool:
        result = subprocess.run(
            ["sudo", "virsh", "domid", self.id],
            capture_output=True,
            text=True,
            check=True,
        )

        return result.stdout.strip() != "-"
    def get_info(self) -> dict:
        logger.debug("Collecting information for VM: %s", self.id)

        info = {
            "general": {},
            "cpu": {},
            "stats": {},
        }

        commands = {
            "general": ["dominfo", self.id],
            "cpu": ["cpu-stats", self.id, "--total"],
            "stats": ["domstats", self.id],
        }

        for category, command in commands.items():
            result = subprocess.run(
                ["sudo", "virsh", *command],
                capture_output=True,
                text=True,
                check=False,
                env={**os.environ, "LC_ALL": "C"},
            )

            if result.returncode != 0:
                logger.debug(
                    "Cannot obtain %s information for VM %s: %s",
                    category,
                    self.id,
                    result.stderr.strip(),
                )
                continue

            separator = "=" if category == "stats" else ":"

            for line in result.stdout.splitlines():
                if separator in line:
                    key, value = line.split(separator, 1)
                    info[category][key.strip()] = value.strip()

        return info

    # Creating resources -----
    def create_disk_image(self) -> None:
        create_overlay(self.base_image, self.disk_image)
    def create_cloud_init_iso(self) -> None:

        logger.debug(
            "Generating cloud-init ISO for VM: %s",
            self.id,
        )

        with TemporaryDirectory() as temp_dir:

            directory = Path(temp_dir)

            meta_data = directory / "meta-data"
            network_config = directory / "network-config"
            user_data = directory / "user-data"

            meta_data.write_text(
                yaml.safe_dump(
                    self.generate_meta_data(),
                    sort_keys=False,
                ),
                encoding="utf-8",
            )

            network_config.write_text(
                yaml.safe_dump(
                    self.generate_network_config(),
                    sort_keys=False,
                ),
                encoding="utf-8",
            )

            user_data.write_text(
                "#cloud-config\n"
                + yaml.safe_dump(
                    self.generate_user_data(),
                    sort_keys=False,
                ),
                encoding="utf-8",
            )

            subprocess.run(
                [
                    "genisoimage",
                    "-output", str(self.iso_file.resolve()),
                    "-volid", "cidata",
                    "-joliet",
                    "-rock",
                    "user-data",
                    "meta-data",
                    "network-config",
                ],
                cwd=directory,
                check=True,
            )

        logger.info(
            "Cloud-init ISO generated for VM %s: %s",
            self.id,
            self.iso_file,
        )
    def generate_xml(self, xml_template: Path) -> None:

        logger.debug("Generating XML for VM: %s", self.id)

        parser = etree.XMLParser(remove_blank_text=True)
        tree = etree.parse(str(xml_template), parser)
        root = tree.getroot()

        root.find("name").text = self.id

        devices = root.find("devices")

        # Let libvirt select the appropriate emulator. This adds compatibility with different architectures.
        emulator = devices.find("emulator")

        if emulator is not None:
            devices.remove(emulator)

        # Configure the main QCOW2 disk.
        disk_source = devices.find(
            "disk[@device='disk']/source"
        )

        disk_source.set(
            "file",
            str(self.disk_image.resolve()),
        )

        # Configure the cloud-init CD-ROM.
        cdrom = devices.find("disk[@device='cdrom']")

        cdrom.find("source").set(
            "file",
            str(self.iso_file.resolve()),
        )

        # Generate network interfaces.
        interface_template = devices.find("interface")

        devices.remove(interface_template)

        for interface in self.interfaces:

            new_interface = deepcopy(interface_template)

            new_interface.find("source").set(
                "bridge",
                interface.network,
            )

            devices.append(new_interface)

            logger.debug(
                "XML interface added: %s -> %s",
                interface.name,
                interface.network,
            )

        tree.write(
            str(self.xml_file),
            pretty_print=True,
            encoding="UTF-8",
            xml_declaration=True,
        )

        logger.debug("XML generated: %s", self.xml_file)

    # Cloud-init configuration generation -----
    def generate_meta_data(self) -> dict:

        return {
            "instance-id": f"{self.id}-{uuid4()}",
            "local-hostname": self.id,
        }    
    def generate_network_config(self) -> dict:

        ethernets = {}

        for interface in self.interfaces:

            config = {
                "dhcp4": False,
                "addresses": [
                    str(interface.address)
                ],
            }

            routes = []

            for route in interface.routes:

                if route.destination.prefixlen == 0:

                    config["gateway4"] = str(route.gateway)

                else:

                    routes.append({
                        "to": str(route.destination),
                        "via": str(route.gateway),
                    })

            if routes:
                config["routes"] = routes

            ethernets[interface.name] = config

        return {
            "version": 2,
            "ethernets": ethernets,
        }
    def generate_user_data(self) -> dict:

        return {
            "hostname": self.id,
            "manage_etc_hosts": True,
            "write_files": [
                {
                    "path": "/etc/sysctl.d/99-auto-p2.conf",
                    "content": (
                        f"net.ipv4.ip_forward="
                        f"{int(self.ip_forwarding)}\n"
                    ),
                }
            ],
            "runcmd": [
                f"sysctl -w net.ipv4.ip_forward="
                f"{int(self.ip_forwarding)}"
            ],
        }
            
@dataclass
class Client(VM):

    role: MachineRole = field(
        default=MachineRole.CLIENT,
        init=False,
    )

    def generate_user_data(self) -> dict:

        config = super().generate_user_data()

        config["runcmd"].extend([
            "systemctl disable --now apache2",
            "systemctl disable --now haproxy",
        ])

        return config

@dataclass
class Server(VM):

    role: MachineRole = field(
        default=MachineRole.SERVER,
        init=False,
    )

    def generate_user_data(self) -> dict:

        config = super().generate_user_data()

        config["write_files"].append({
            "path": "/var/www/html/index.html",
            "content": f"{self.id}\n",
        })

        config["runcmd"].extend([
            "systemctl disable --now haproxy",
            "systemctl enable apache2",
            "systemctl restart apache2",
        ])

        return config

@dataclass
class Router(VM):

    role: MachineRole = field(
        default=MachineRole.ROUTER,
        init=False,
    )

    ip_forwarding: bool = field(
        default=True,
        init=False,
    )

    def generate_user_data(self) -> dict:

        config = super().generate_user_data()

        config["runcmd"].extend([
            "systemctl disable --now apache2",
            "systemctl disable --now haproxy",
        ])

        return config

@dataclass
class Firewall(Router):
    role: MachineRole = field(
        default=MachineRole.FIREWALL,
        init=False,
    )
    default_policy: str = "accept" # With no rules it's a normal router
    rules: list[FirewallRule] = field(default_factory=list)
    def generate_user_data(self) -> dict:
        config = super().generate_user_data()

        config["write_files"].append({
            "path": "/etc/nftables.conf",
            "content": self.generate_nftables_config(),
            "permissions": "0644",
        })

        config["runcmd"].append(
            "nft -c -f /etc/nftables.conf"
            " && systemctl enable nftables"
            " && systemctl restart nftables"
        )

        return config
    def generate_nftables_config(self) -> str:
        lines = [
            "#!/usr/sbin/nft -f",
            "",
            "flush ruleset",
            "",
            "table ip firewall {",
            "    chain forward {",
            "        type filter hook forward priority 0;",
            f"        policy {self.default_policy};",
            "",
            "        ct state invalid drop",
            "        ct state established,related accept",
            "",
        ]

        for rule in self.rules:
            parts = []

            if rule.source is not None:
                parts.extend(["ip saddr", str(rule.source)])

            if rule.destination is not None:
                parts.extend(["ip daddr", str(rule.destination)])

            if rule.protocol is not None:
                if rule.port is not None:
                    parts.extend([
                        rule.protocol,
                        "dport",
                        str(rule.port),
                    ])
                else:
                    parts.extend(["ip protocol", rule.protocol])

            parts.extend(["counter", rule.action])

            lines.append("        " + " ".join(parts))

        lines.extend([
            "    }",
            "}",
            "",
        ])

        return "\n".join(lines)


@dataclass
class LoadBalancer(Router):

    role: MachineRole = field(
        default=MachineRole.LOAD_BALANCER,
        init=False,
    )

    backend_servers: list[Server] = field(
        default_factory=list,
    )
    
    def generate_user_data(self) -> dict:

        config = super().generate_user_data()

        config["write_files"].append({
            "path": "/etc/haproxy/haproxy.cfg",
            "content": self.generate_haproxy_config(),
            "append": True,
        })

        config["runcmd"].extend([
            "haproxy -c -f /etc/haproxy/haproxy.cfg",
            "systemctl enable haproxy",
            "systemctl restart haproxy",
        ])

        return config
    def generate_haproxy_config(self) -> str:

        lines = [
            "",
            "frontend lb",
            "    bind *:80",
            "    mode http",
            "    default_backend webservers",
            "",
            "backend webservers",
            "    mode http",
            "    balance roundrobin",
        ]

        for server in self.backend_servers:

            address = server.interfaces[0].address.ip

            lines.append(
                f"    server {server.id} {address}:80 check"
            )

        lines.extend([
            "",
            "listen stats",
            "    bind *:8001",
            "    mode http",
            "    stats enable",
            "    stats uri /",
            "    stats hide-version",
            "    stats refresh 10s",
            "    stats auth admin:cdps",
            "",
        ])

        return "\n".join(lines)