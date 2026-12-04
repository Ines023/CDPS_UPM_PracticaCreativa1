import logging
import subprocess
from dataclasses import dataclass
from enum import Enum
from ipaddress import IPv4Address, IPv4Network

logger = logging.getLogger(__name__)

class NetworkRole(str, Enum):
    CLIENT = "client"
    SERVER = "server"
    TRANSIT = "transit"

@dataclass
class NET:
    id: str
    role: NetworkRole
    subnet: IPv4Network
    gateway_id: str | None = None
    gateway_address: IPv4Address | None = None

    def create_net(self) -> None:
        logger.debug("Creating network: %s", self.id)
        subprocess.run(
            ["sudo", "ovs-vsctl", "add-br", self.id],
            check=True,
        )
        logger.debug("Network %s created successfully.", self.id)

    def destroy_net(self) -> None:
        logger.debug("Destroying network: %s", self.id)
        subprocess.run(["sudo", "ovs-vsctl", "--if-exists", "del-br", self.id],
            check=True,
        )
        logger.debug("Network %s destroyed successfully.", self.id)
    
    # State and monitoring ---
    def check_net(self) -> bool:
        logger.debug("Checking network: %s", self.id)
        result = subprocess.run(
            ["sudo", "ovs-vsctl", "br-exists", self.id],
            check=False,
            capture_output=True,
        )
        exists = result.returncode == 0
        logger.debug("Network %s exists: %s", self.id, exists)
        return exists
    def get_ports(self) -> list[str]:
        result = subprocess.run(
            ["sudo", "ovs-vsctl", "list-ports", self.id],
            capture_output=True,
            text=True,
            check=True,
        )

        return result.stdout.splitlines()