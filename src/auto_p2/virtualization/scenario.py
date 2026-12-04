from collections import deque
import logging
from dataclasses import dataclass, field
from pathlib import Path
from ipaddress import IPv4Network, IPv4Interface, IPv4Address
import subprocess
import time
import os
from datetime import datetime

from auto_p2.virtualization.vm import VM, FirewallRule, Interface, Client, MachineRole, Route, Server, Router, Firewall, LoadBalancer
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
        self._assign_backend_servers()
        self._build_routes()

        logger.info(
            "Scenario %s object built successfully: %d networks, %d VMs",
            self.name,
            len(self.networks),
            len(self.machines),
        ) 
        logger.debug(self.__repr__()) 
        
    
    def define(
        self,
        base_image: Path,
        xml_template: Path,
    ) -> None:

        logger.info("Defining scenario: %s", self.name)

        for network in self.networks.values():
            network.create_net()

        self._configure_host_interfaces()

        for vm in self.machines.values():
            vm.define_vm(
                base_image,
                xml_template,
            )

        logger.info(
            "Scenario %s defined successfully.",
            self.name,
        )

    def start(self, machine_id: str | None = None ) -> None:
        if machine_id is not None:
            logger.info("Starting scenario: %s, machine: %s", self.name, machine_id)
            vm = self.get_machine(machine_id)
            vm.start_vm()
            vm.show_console_vm()
            return
        
        logger.info("Starting scenario: %s", self.name)

        for vm in self.machines.values():
            vm.start_vm()

        for vm in self.machines.values():
            vm.show_console_vm()

        logger.info("Scenario %s started successfully.", self.name)

    def stop(self, machine_id: str | None = None) -> None:
        if machine_id is not None:
            logger.info("Stopping scenario: %s, machine: %s", self.name, machine_id)
            vm = self.get_machine(machine_id)
            vm.stop_vm()
            return

        logger.info("Stopping scenario: %s", self.name)

        for vm in self.machines.values():
            vm.stop_vm()

        logger.info("Shutdown requested for all VMs in scenario %s.", self.name)

    def undefine(self) -> None:
        logger.info("Undefining scenario: %s", self.name)

        active_vms = [
            vm.id
            for vm in self.machines.values()
            if vm.is_active()
        ]

        if active_vms:
            raise RuntimeError(
                f"Cannot undefine scenario. Active VMs: "
                f"{', '.join(active_vms)}"
            )

        for vm in self.machines.values():
            vm.undefine_vm()

        for network in self.networks.values():
            network.destroy_net()

        logger.info("Scenario %s undefined successfully.", self.name)

    # Console and monitoring ---
    def console(self, machine_id: str | None = None) -> None:
        if machine_id is not None:
            logger.info("Opening console for scenario: %s, machine: %s", self.name, machine_id)
            vm = self.get_machine(machine_id)
            if not vm.is_active():
                raise RuntimeError(f"VM {machine_id} is not running.")
            vm.show_console_vm()
            return

        logger.info("Opening consoles for all VMs in scenario: %s", self.name)

        for vm in self.machines.values():
            if not vm.is_active():
                logger.warning(
                    "Skipping VM %s: not running.",
                    vm.id,
                )
                continue
            vm.show_console_vm()

        logger.info("Scenario %s consoles opened successfully.", self.name)
    def monitor(self, interval: float = 2.0) -> None:
        logger.info("Monitoring scenario: %s", self.name)

        previous_stats = {}

        while True:
            defined_machines = self.get_defined_machines()
            current_stats = {}
            machine_rows = []
            activity_rows = []

            for vm in self.machines.values():

                if vm.id not in defined_machines:
                    machine_rows.append(
                        (vm.id, vm.role.value, "not defined", "-", "-", "-")
                    )
                    continue

                info = vm.get_info()
                general = info["general"]
                stats = info["stats"]

                state = general.get("State", "unknown")
                vcpus = int(stats.get("vcpu.current", general.get("CPU(s)", 0)))
                memory = stats.get("balloon.current")

                memory = (
                    f"{int(memory) / 1024:.0f}"
                    if memory is not None else "-"
                )

                cpu_usage = "-"
                rx_rate = "-"
                tx_rate = "-"
                read_rate = "-"
                write_rate = "-"

                if state == "running":

                    # Collect cumulative counters.
                    current = {
                        "time": time.monotonic(),
                        "cpu": int(stats.get("cpu.time", 0)),
                        "rx": sum(
                            int(value)
                            for key, value in stats.items()
                            if key.startswith("net.")
                            and key.endswith(".rx.bytes")
                        ),
                        "tx": sum(
                            int(value)
                            for key, value in stats.items()
                            if key.startswith("net.")
                            and key.endswith(".tx.bytes")
                        ),
                        "read": sum(
                            int(value)
                            for key, value in stats.items()
                            if key.startswith("block.")
                            and key.endswith(".rd.bytes")
                        ),
                        "write": sum(
                            int(value)
                            for key, value in stats.items()
                            if key.startswith("block.")
                            and key.endswith(".wr.bytes")
                        ),
                    }

                    previous = previous_stats.get(vm.id)

                    if previous is not None:
                        elapsed = current["time"] - previous["time"]

                        if elapsed > 0 and all(
                            current[key] >= previous[key]
                            for key in ("cpu", "rx", "tx", "read", "write")
                        ):
                            if vcpus > 0 and "cpu.time" in stats:
                                cpu_usage = (
                                    (current["cpu"] - previous["cpu"])
                                    / (elapsed * 1e9 * vcpus)
                                    * 100
                                )
                                cpu_usage = f"{cpu_usage:.1f}"

                            rx_rate = (
                                current["rx"] - previous["rx"]
                            ) / elapsed / 1024

                            tx_rate = (
                                current["tx"] - previous["tx"]
                            ) / elapsed / 1024

                            read_rate = (
                                current["read"] - previous["read"]
                            ) / elapsed / 1024

                            write_rate = (
                                current["write"] - previous["write"]
                            ) / elapsed / 1024

                            rx_rate = f"{rx_rate:.1f}"
                            tx_rate = f"{tx_rate:.1f}"
                            read_rate = f"{read_rate:.1f}"
                            write_rate = f"{write_rate:.1f}"

                    current_stats[vm.id] = current

                machine_rows.append((
                    vm.id,
                    vm.role.value,
                    state,
                    str(vcpus) if vcpus else "-",
                    cpu_usage,
                    memory,
                ))

                activity_rows.append((
                    vm.id,
                    rx_rate,
                    tx_rate,
                    read_rate,
                    write_rate,
                ))

            network_rows = []

            for network in self.networks.values():
                exists = network.check_net()
                state = "available" if exists else "not defined"
                ports = network.get_ports() if exists else []

                network_rows.append((
                    network.id,
                    str(network.subnet),
                    state,
                    ", ".join(ports) or "-",
                ))
            
            previous_stats = current_stats

            # Refresh the terminal.
            print("\033[H\033[J", end="")

            print(f"Scenario: {self.name}")
            print(f"Last update: {datetime.now():%H:%M:%S}")
            print(f"Refresh interval: {interval:g}s")

            # Virtual machines.
            print("\nVIRTUAL MACHINES")
            print("-" * 75)

            print(
                f"{'ID':<10}"
                f"{'ROLE':<20}"
                f"{'STATE':<15}"
                f"{'VCPUs':<8}"
                f"{'CPU %':<10}"
                f"{'RAM MiB'}"
            )

            print("-" * 75)

            for row in machine_rows:
                print(
                    f"{row[0]:<10}"
                    f"{row[1]:<20}"
                    f"{row[2]:<15}"
                    f"{row[3]:<8}"
                    f"{row[4]:<10}"
                    f"{row[5]}"
                )

            # Network and disk activity.
            print("\nNETWORK AND DISK ACTIVITY (KiB/s)")
            print("-" * 60)

            print(
                f"{'ID':<10}"
                f"{'RX':<12}"
                f"{'TX':<12}"
                f"{'READ':<12}"
                f"{'WRITE'}"
            )

            print("-" * 60)

            for row in activity_rows:
                print(
                    f"{row[0]:<10}"
                    f"{row[1]:<12}"
                    f"{row[2]:<12}"
                    f"{row[3]:<12}"
                    f"{row[4]}"
                )

            # Virtual networks.
            print("\nNETWORKS")
            print("-" * 75)

            print(
                f"{'ID':<10}"
                f"{'SUBNET':<20}"
                f"{'STATE':<15}"
                f"{'PORTS'}"
            )

            print("-" * 75)

            for row in network_rows:
                print(
                    f"{row[0]:<10}"
                    f"{row[1]:<20}"
                    f"{row[2]:<15}"
                    f"{row[3]}"
                )

            print("\nPress Ctrl+C to exit.")

            time.sleep(interval)

    # Resource queries ---
    def get_machine(self, machine_id: str) -> VM:
        if machine_id not in self.machines:
            raise ValueError(f"Unknown machine: {machine_id}")

        return self.machines[machine_id]
    def get_defined_machines(self) -> set[str]:
        result = subprocess.run(
            ["sudo", "virsh", "list", "--all", "--name"],
            capture_output=True,
            text=True,
            check=True,
        )

        return set(result.stdout.split())
    
    # Scenario building helpers ---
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
    def _build_host_interfaces(self, scenario: dict) -> None:

        for definition in scenario.get("host", []):

            host_id = definition["id"]
            net_id = definition["network"]

            self.host_interfaces[host_id] = Interface(
                name=net_id,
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

                vm = router_classes[role](id=definition["id"])

                if isinstance(vm, Firewall):
                    vm.default_policy = definition.get("default_policy", "accept")

                    for rule in definition.get("rules", []):
                        vm.rules.append(
                            FirewallRule(
                                action=rule["action"],
                                protocol=rule.get("protocol"),
                                source=(
                                    IPv4Network(rule["source"])
                                    if "source" in rule else None
                                ),
                                destination=(
                                    IPv4Network(rule["destination"])
                                    if "destination" in rule else None
                                ),
                                port=rule.get("port"),
                            )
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
                                routes=[
                                    Route(
                                        destination=IPv4Network("0.0.0.0/0"),
                                        gateway=network.gateway_address,
                                    ),
                                ],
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
    def _assign_backend_servers(self) -> None:

        for vm in self.machines.values():

            if not isinstance(vm, Server):
                continue

            network = self.networks[vm.interfaces[0].network]

            gateway = self.machines.get(network.gateway_id)

            if isinstance(gateway, LoadBalancer):

                gateway.backend_servers.append(vm)

                logger.debug(
                    "Server %s assigned to load balancer %s",
                    vm.id,
                    gateway.id,
                )

    # Address allocation helpers ---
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

    # Routing --
    def _build_routes(self) -> None:

        logger.debug("Building static routes.")

        routers = [
            vm for vm in self.machines.values()
            if isinstance(vm, Router)
        ]

        for router in routers:

            self._calculate_routes(
                router.interfaces,
                routers,
                router.id,
            )

        if self.host_interfaces:

            self._calculate_routes(
                list(self.host_interfaces.values()),
                routers,
                "Host",
            )

        logger.debug("Static routes built successfully.")
    def _get_connected_routers(
        self,
        net_id: str,
        routers: list[Router],
    ) -> list[tuple[Router, Interface]]:

        connected_routers = []

        for router in routers:

            for interface in router.interfaces:

                if interface.network == net_id:

                    connected_routers.append(
                        (router, interface)
                    )

        return connected_routers
    def _calculate_routes(
        self,
        interfaces: list[Interface],
        routers: list[Router],
        owner_id: str,
    ) -> None:

        logger.debug("Calculating routes for %s", owner_id)

        # Using BFS: Breadth First Search to find the shortest paths
        visited = {
            interface.network
            for interface in interfaces
        }

        # FIFO queue
        queue = deque()

        # Start from all directly connected networks.
        for interface in interfaces:
            # (network_id, interface, gateway)
            queue.append(
                (interface.network, interface, None)
            )

        while queue:

            net_id, outgoing_interface, gateway = queue.popleft()

            for router, router_interface in self._get_connected_routers(
                net_id,
                routers,
            ):

                # A router cannot use itself as a gateway.
                if router.id == owner_id:
                    continue

                # Preserve the first gateway along the path.
                next_gateway = (
                    router_interface.address.ip
                    if gateway is None
                    else gateway
                )

                for interface in router.interfaces:

                    destination_id = interface.network

                    if destination_id in visited:
                        continue

                    visited.add(destination_id)

                    destination = self.networks[destination_id].subnet

                    route = Route(
                        destination=destination,
                        gateway=next_gateway,
                    )

                    outgoing_interface.routes.append(route)

                    logger.debug(
                        "Route added: %s (%s) -> %s via %s",
                        owner_id,
                        outgoing_interface.name,
                        route.destination,
                        route.gateway,
                    )

                    queue.append(
                        (
                            destination_id,
                            outgoing_interface,
                            next_gateway,
                        )
                    )

    # Host interface configuration ---
    def _configure_host_interfaces(self) -> None:

        for interface in self.host_interfaces.values():

            logger.debug(
                "Configuring host interface: %s",
                interface.name,
            )

            subprocess.run(
                ["sudo", "ifconfig", interface.name, "up"],
                check=True,
            )

            subprocess.run(
                [
                    "sudo", "ifconfig",
                    interface.name,
                    str(interface.address),
                ],
                check=True,
            )

            for route in interface.routes:

                subprocess.run(
                    [
                        "sudo", "ip", "route", "add",
                        str(route.destination),
                        "via", str(route.gateway),
                    ],
                    check=True,
                )

            logger.info(
                "Host interface %s configured successfully",
                interface.name,
            )
