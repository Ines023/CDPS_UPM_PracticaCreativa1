import logging
from dataclasses import dataclass, field
from ipaddress import IPv4Address, IPv4Interface
from enum import Enum
from pathlib import Path

logger = logging.getLogger(__name__)


class MachineRole(str, Enum):
    CLIENT = "client"
    SERVER = "server"
    ROUTER = "router"
    FIREWALL = "firewall"
    LOAD_BALANCER = "load_balancer"


@dataclass
class Interface:
    name: str
    network: str
    address: IPv4Interface
    gateway: IPv4Address | None = None


@dataclass
class VM:
    id: str
    interfaces: list[Interface] = field(default_factory=list)

    role: MachineRole = field(init=False)
    ip_forwarding: bool = field(default=False, init=False)


    def define_vm(self, base_image: Path) -> None:
        logger.debug("Defining VM: %s with base image: %s", self.id, base_image)

    def start_vm(self) -> None:
        logger.debug("Starting VM: %s", self.name)

    def show_console_vm(self) -> None:
        logger.debug("Opening console: %s", self.name)

    def stop_vm(self) -> None:
        logger.debug("Stopping VM: %s", self.name)

    def undefine_vm(self) -> None:
        logger.debug("Undefining VM: %s", self.name)
        
@dataclass
class Client(VM):
    role: MachineRole = field(
        default=MachineRole.CLIENT,
        init=False,
    )


@dataclass
class Server(VM):
    role: MachineRole = field(
        default=MachineRole.SERVER,
        init=False,
    )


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


@dataclass
class Firewall(Router):
    role: MachineRole = field(
        default=MachineRole.FIREWALL,
        init=False,
    )


@dataclass
class LoadBalancer(Router):
    role: MachineRole = field(
        default=MachineRole.LOAD_BALANCER,
        init=False,
    )