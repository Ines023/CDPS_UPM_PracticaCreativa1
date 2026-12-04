import logging
from dataclasses import dataclass, field
from pathlib import Path
from ipaddress import IPv4Network, IPv4Interface, IPv4Address
import socket

from auto_p2.virtualization.vm import VM, Interface, Client, Server, Router, Firewall, LoadBalancer
from auto_p2.virtualization.network import NET, NetworkRole

logger = logging.getLogger(__name__)


@dataclass
class Scenario:
    name: str
    networks: dict[str, NET] = field(default_factory=dict)
    machines: dict[str, VM] = field(default_factory=dict)
    host_interfaces: dict[str, Interface] = field(default_factory=dict)
    
    #This overrides automatically generated __init__ method
    def __init__(self, scenario: dict) -> None:

        self.name: str = scenario["name"]
        self.networks: dict[str, NET] = {}
        self.machines: dict[str, VM] = {}
        self.host_interfaces: dict[str, Interface] = {}

        logger.info("Building scenario: %s", self.name)

        self._build_networks(scenario)

        reserved_ips = self._reserve_explicit_addresses(scenario)

        self._build_host_interfaces(scenario)
        self._build_routers(scenario, reserved_ips)
        self._build_endpoints(scenario, reserved_ips)

        logger.info(
            "Scenario %s object built successfully: %d networks, %d VMs",
            self.name,
            len(self.networks),
            len(self.machines),
        ) 
        logger.debug(self.__repr__()) 
        
    
    def define(self, image: Path) -> None:
        logger.debug("Defining scenario: %s", self.name)


    def start(self) -> None:
        logger.info("Starting scenario.")


    def stop(self) -> None:
        logger.info("Stopping scenario.")


    def undefine(self) -> None:
        logger.info("Undefining scenario.")


    def _build_networks(self, scenario: dict) -> None:

        for role, definitions in scenario["networks"].items():

            for definition in definitions:

                network = NET(
                    id=definition["id"],
                    role=NetworkRole(role),
                    subnet=IPv4Network(definition["subnet"]),
                    gateway_id=definition.get("gateway"),  # or NONE if not present
                    gateway_address=None,  # will be set later
                )

                self.networks[network.id] = network

                logger.debug(
                    "Network built: %s (role=%s, subnet=%s)",
                    network.id,
                    network.role.value,
                    network.subnet,
                )
    def _reserve_explicit_addresses(
        self,
        scenario: dict,
    ) -> dict[str, set[IPv4Address]]:

        reserved_ips = {
            net_id: set()
            for net_id in self.networks
        }

        for definitions in scenario.get("routers", {}).values():

            for router in definitions:

                for interface in router["interfaces"]:

                    if "address" in interface:

                        net_id = interface["network"]
                        ip = IPv4Interface(interface["address"]).ip

                        reserved_ips[net_id].add(ip)

        for host in scenario.get("host", []):

            net_id = host["network"]
            ip = IPv4Interface(host["address"]).ip

            reserved_ips[net_id].add(ip)

        logger.debug("Reserved explicit IPs: %s", reserved_ips)

        return reserved_ips
    
    def _allocate_address(
        self,
        net_id: str,
        reserved_ips: dict[str, set[IPv4Address]],
    ) -> IPv4Interface:
        # Return the first available IP address in the network that is not reserved
        subnet = self.networks[net_id].subnet

        for ip in subnet.hosts():

            if ip not in reserved_ips[net_id]:

                reserved_ips[net_id].add(ip)

                address = IPv4Interface(
                    f"{ip}/{subnet.prefixlen}"
                )

                logger.debug(
                    "Allocated address %s in network %s",
                    address,
                    net_id,
                )

                return address

        raise RuntimeError(
            f"No available IP addresses in network {net_id}"
        )
    def _build_host_interfaces(self, scenario: dict) -> None:

        used_names = {
            name for _, name in socket.if_nameindex()
        }

        index = 0

        for definition in scenario.get("host", []):

            host_id = definition["id"]
            net_id = definition["network"]

            while f"eth{index}" in used_names:
                index += 1

            interface_name = f"eth{index}"
            used_names.add(interface_name)

            self.host_interfaces[host_id] = Interface(
                name=interface_name,
                network=net_id,
                address=IPv4Interface(definition["address"]),
            )

            logger.debug(
                "Host attachment built: %s (%s)",
                host_id,
                self.host_interfaces[host_id],
            )
            
    def _build_routers(
        self,
        scenario: dict,
        reserved_ips: dict[str, set[IPv4Address]],
    ) -> None:

        router_classes = {
            "router": Router,
            "firewall": Firewall,
            "load_balancer": LoadBalancer,
        }

        for role, definitions in scenario.get("routers", {}).items():

            for definition in definitions:

                vm = router_classes[role](
                    id=definition["id"],
                )

                for index, interface in enumerate(
                    definition["interfaces"]
                ):

                    net_id = interface["network"]
                    network = self.networks[net_id]

                    if "address" in interface:

                        address = IPv4Interface(
                            interface["address"]
                        )

                    else:

                        address = self._allocate_address(
                            net_id,
                            reserved_ips,
                        )

                    vm.interfaces.append(
                        Interface(
                            name=f"eth{index}",
                            network=net_id,
                            address=address,
                        )
                    )

                    if network.gateway_id == vm.id:
                        network.gateway_address = address.ip

                self.machines[vm.id] = vm

                logger.debug(
                    "Machine built: %s (role=%s, interfaces=%d)",
                    vm.id,
                    vm.role.value,
                    len(vm.interfaces),
                )
                
    def _build_endpoints(
        self,
        scenario: dict,
        reserved_ips: dict[str, set[IPv4Address]],
    ) -> None:

        endpoint_classes = {
            "client": Client,
            "server": Server,
        }

        for role, vm_class in endpoint_classes.items():

            definitions = scenario["networks"].get(role, [])

            for definition in definitions:

                net_id = definition["id"]
                network = self.networks[net_id]

                id_base = definition[f"{role}_id_base"]
                count = definition[f"num_{role}s"]

                for index in range(1, count + 1):

                    machine_id = f"{id_base}{index}"

                    address = self._allocate_address(
                        net_id,
                        reserved_ips,
                    )

                    vm = vm_class(
                        id=machine_id,
                        interfaces=[
                            Interface(
                                name="eth0",
                                network=net_id,
                                address=address,
                                gateway=network.gateway_address,
                            )
                        ],
                    )

                    self.machines[vm.id] = vm

                    logger.debug(
                        "Machine built: %s (role=%s, address=%s, gateway=%s)",
                        vm.id,
                        vm.role.value,
                        address,
                        network.gateway_address,
                    )

