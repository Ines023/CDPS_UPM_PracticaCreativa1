from pathlib import Path

import yaml
import re
import json
import logging

from jsonschema import FormatChecker, validate, ValidationError
from ipaddress import IPv4Network, IPv4Interface
from itertools import combinations

from importlib.resources import files

SCHEMA_PATH = files("auto_p2.validation").joinpath(
    "scenario_schema.json"
)

logger = logging.getLogger(__name__)

# Custom format checker ---

format_checker = FormatChecker()

@format_checker.checks("ipv4-network", raises=ValueError)
def check_ipv4_network(value: str) -> bool:
    IPv4Network(value)
    return True

@format_checker.checks("ipv4-interface", raises=ValueError)
def check_ipv4_interface(value: str) -> bool:
    IPv4Interface(value)
    return True

# Main validation functions ---

def validate_scenario( yaml_path: Path, parameters: dict[str, int]) -> dict:
    logger.info(f"Validating scenario file: {yaml_path}")
    try:
        with yaml_path.open("r", encoding="utf-8") as file:
            content = file.read()
        logger.debug(f"Scenario template loaded. (YAML)")

        data = resolve_parameters(parameters, content)
        
        with SCHEMA_PATH.open("r", encoding="utf-8") as schema_file:
            schema = json.load(schema_file)
        
        logger.debug(f"Scenario schema loaded. (JSON)")
        
        validate_yaml_structure(data, schema)
        scenario = data["scenario"]
        validate_topology(scenario)
        logger.info(
            "Scenario '%s' successfully validated",
            scenario["name"],
        )
        return scenario
    except (ValueError, yaml.YAMLError) as e:
        logger.error(f"Validation error: {e}")
        raise

def resolve_parameters(parameters: dict[str, int], content: str) -> dict:
    for name in re.findall(r"\$\{(\w+)\}", content):
        if name not in parameters:
            raise ValueError(f"Missing scenario parameter: {name}")

        content = content.replace(
            "${" + name + "}",
            str(parameters[name]),
        )
        
        logger.debug(f"Resolved parameter: {name} = {parameters[name]}")

    return yaml.safe_load(content)

def validate_yaml_structure(data: dict, schema: dict) -> None:
    try:
        validate(instance=data, schema=schema, format_checker=format_checker)
        logger.debug("YAML structure validation passed.")
    except ValidationError as e:
        raise ValueError(f"YAML structure validation error: {e.message}") from e
    
def validate_topology(scenario: dict) -> None:
    logger.debug("Starting topology validation.")
    networks = validate_networks(scenario)
    logger.debug("Network validation passed.")
    routers = validate_routers(scenario, networks)
    logger.debug("Router validation passed.")

    validate_network_attachments(networks, routers)
    logger.debug("Network attachment validation passed.")
    validate_connectivity(networks, routers)
    logger.debug("Connectivity validation passed.")
    validate_hosts(scenario, networks)
    logger.debug("Host attachment validation passed.")

    reserved_ips = validate_explicit_addresses(
        scenario, networks, routers
    )
    logger.debug("Explicit address validation passed.")

    validate_network_capacity(
        networks, routers, reserved_ips
    )
    logger.debug("Network capacity validation passed.")
    
    validate_machine_ids(networks, routers)
    logger.debug("Machine ID validation passed.")
    
    logger.debug("Topology validation completed successfully.")

# Topology validation ---

def validate_networks(scenario: dict) -> dict:
    networks = {}

    for role, descriptions in scenario["networks"].items():
        for description in descriptions:
            net_id = description["id"]

            # Unique network IDs
            if net_id in networks:
                raise ValueError(
                    f"Duplicate network ID: {net_id}"
                )

            # Valid bridge name: Linux bridge names can only contain alphanumeric characters, dashes, and underscores, and must be 15 characters or less.
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,15}", net_id):
                raise ValueError(
                    f"Invalid network ID: {net_id}"
                )

            subnet = IPv4Network(description["subnet"])

            # Validate subnet size according to network role
            max_prefixlen = 31 if role == "transit" else 30

            if subnet.prefixlen > max_prefixlen:
                raise ValueError(
                    f"Subnet {subnet} is too small for "
                    f"{role} network {net_id}"
                )
            
            networks[net_id] = {
                **description,
                "role": role,
                "subnet": subnet,
            }

            logger.debug(f"Validated network: {net_id} with subnet {subnet} and role {role}")

    # At least one network
    if not networks:
        raise ValueError("The scenario contains no networks")

    # Non-overlapping subnets
    for first, second in combinations(networks.values(), 2):
        if first["subnet"].overlaps(second["subnet"]):
            raise ValueError(
                f"Overlapping subnets: "
                f"{first['id']} ({first['subnet']}) and "
                f"{second['id']} ({second['subnet']})"
            )
            
    logger.debug(f"Total networks validated: {len(networks)}")
    
    return networks

def validate_routers( scenario: dict, networks: dict ) -> dict:
    routers = {}

    for role, definitions in scenario.get("routers", {}).items():
        for definition in definitions:
            router_id = definition["id"]

            # Unique router IDs
            if router_id in routers:
                raise ValueError(
                    f"Duplicate router ID: {router_id}"
                )

            # Valid router ID: Alphanumeric characters, dashes, and underscores
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", router_id):
                raise ValueError(
                    f"Invalid router ID: {router_id}"
                )

            connected_networks = set()

            for interface in definition["interfaces"]:
                net_id = interface["network"]

                # Existing network
                if net_id not in networks:
                    raise ValueError(
                        f"{router_id} references unknown "
                        f"network {net_id}"
                    )

                # One connection per network
                if net_id in connected_networks:
                    raise ValueError(
                        f"{router_id} has multiple interfaces "
                        f"connected to {net_id}"
                    )

                connected_networks.add(net_id)

                # Explicit addresses in transit networks
                if (
                    networks[net_id]["role"] == "transit"
                    and "address" not in interface
                ):
                    raise ValueError(
                        f"{router_id} requires an explicit "
                        f"address on transit network {net_id}"
                    )
                logger.debug(
                    "Router %s interface: network=%s, address=%s",
                    router_id,
                    net_id,
                    interface.get("address", "automatic"),
                )
            # At least two connected networks
            if len(connected_networks) < 2:
                raise ValueError(
                    f"{router_id} must connect at least "
                    f"two different networks"
                )

            routers[router_id] = {
                **definition,
                "role": role,
            }
            
            logger.debug(
                "Validated router: %s (role=%s, interfaces=%d)",
                router_id,
                role,
                len(connected_networks),
            )

    return routers
        
def validate_network_attachments( networks: dict, routers: dict ) -> None:
    for net_id, network in networks.items():
        connected_routers = {
            router_id
            for router_id, router in routers.items()
            if any(
                interface["network"] == net_id
                for interface in router["interfaces"]
            )
        }
        logger.debug(
            "Network %s attached routers: %s",
            net_id,
            ", ".join(sorted(connected_routers)),
        )
        # Transit networks must connect at least two routers
        if network["role"] == "transit":
            if len(connected_routers) < 2:
                raise ValueError(
                    f"Transit network {net_id} must "
                    f"connect at least two routers"
                )
            logger.debug(
                "Transit network %s has %d connected routers.",
                net_id,
                len(connected_routers),
            )
            continue
        else: # Client and server networks must connect exactly one router
            gateway_id = network["gateway"]

            # The network's gateway exists
            if gateway_id not in routers:
                raise ValueError(
                    f"Network {net_id} references unknown "
                    f"gateway {gateway_id}"
                )

            # The gateway is connected to the network
            if gateway_id not in connected_routers:
                raise ValueError(
                    f"Gateway {gateway_id} is not connected "
                    f"to network {net_id}"
                )
                
            # Only one router is connected to the network
            if len(connected_routers) != 1:
                raise ValueError(
                    f"Network {net_id} must have exactly "
                    f"one router attached"
                )
            logger.debug(
                "Network %s gateway: %s",
                net_id,
                gateway_id,
            )

def validate_connectivity( networks: dict, routers: dict ) -> None:
    # Dictionary to store each network with a set of its directly connected networks
    adjacency = { net_id: set() for net_id in networks }

    # Networks connected by each router
    for router in routers.values():
        connected = [
            interface["network"]
            for interface in router["interfaces"]
        ]

        # Add all networks in each others' set
        for first, second in combinations(connected, 2):
            adjacency[first].add(second)
            adjacency[second].add(first)

    logger.debug("Network adjacency graph: %s", adjacency)
    
    # Depth-first search to find all reachable networks from an arbitrary starting network
    visited = set()
    pending = [next(iter(networks))]

    while pending:
        net_id = pending.pop()

        if net_id in visited:
            continue

        visited.add(net_id)
        logger.debug("Visiting network: %s", net_id)
        pending.extend(adjacency[net_id] - visited)

    if visited != set(networks):
        disconnected = set(networks) - visited

        raise ValueError(
            f"Disconnected topology. Unreachable networks: "
            f"{', '.join(sorted(disconnected))}"
        )
    logger.debug(
        "All %d networks are topologically connected.",
        len(visited),
    )

def validate_hosts( scenario: dict, networks: dict ) -> None:
    host_ids = set()
    connected_networks = set()

    for host_attachment in scenario.get("host", []):
        host_id = host_attachment["id"]
        net_id = host_attachment["network"]

        # Unique host attachment IDs
        if host_id in host_ids:
            raise ValueError(
                f"Duplicate host attachment ID: {host_id}"
            )

        # The host is connected to an existing network
        if net_id not in networks:
            raise ValueError(
                f"Host {host_id} references unknown "
                f"network {net_id}"
            )

        # Only one host attachment per network
        if net_id in connected_networks:
            raise ValueError(
                f"Multiple host attachments to {net_id}"
            )

        host_ids.add(host_id)
        connected_networks.add(net_id)
        logger.debug(
            "Validated host attachment: %s (network=%s, address=%s)",
            host_id,
            net_id,
            host_attachment["address"],
        )
        
# Address validation ---

def validate_explicit_addresses( scenario: dict, networks: dict, routers: dict ) -> dict:
    # Initialize a dictionary to keep track of reserved IP addresses for each network
    reserved_ips = { net_id: set() for net_id in networks }

    for router_id, router in routers.items():
        for interface in router["interfaces"]:
            if "address" not in interface:
                continue

            reserve_address(
                router_id,
                interface["network"],
                interface["address"],
                networks,
                reserved_ips,
            )

    for host in scenario.get("host", []):
        reserve_address(
            host["id"],
            host["network"],
            host["address"],
            networks,
            reserved_ips,
        )

    return reserved_ips

def reserve_address( owner: str, net_id: str, address: str, networks: dict, reserved_ips: dict, ) -> None:
    interface = IPv4Interface(address)
    subnet = networks[net_id]["subnet"]
    ip = interface.ip

    # Address belongs to the network
    if ip not in subnet:
        raise ValueError(
            f"Address {address} of {owner} "
            f"does not belong to {net_id} ({subnet})"
        )

    # Matching prefix length
    if interface.network.prefixlen != subnet.prefixlen:
        raise ValueError(
            f"Invalid prefix length for {owner}: "
            f"expected /{subnet.prefixlen}, got {address}"
        )

    # Network and broadcast addresses
    if subnet.prefixlen < 31 and ip in (
        subnet.network_address,
        subnet.broadcast_address,
    ):
        raise ValueError(
            f"Address {ip} of {owner} is reserved "
            f"in network {net_id}"
        )

    # Duplicate addresses
    if ip in reserved_ips[net_id]:
        raise ValueError(
            f"Duplicate IP address {ip} "
            f"in network {net_id}"
        )

    reserved_ips[net_id].add(ip)

    logger.debug(
        "Reserved explicit IP: %s (owner=%s, network=%s)",
        interface,
        owner,
        net_id,
    )

def validate_network_capacity( networks: dict, routers: dict, reserved_ips: dict ) -> None:
    # Dictionary to keep track of the number of required IP addresses for each network
    # Initialized with number of explicitly reserved addresses
    required_ip_capacity = {net_id: len(reserved_ips[net_id])for net_id in networks}

    # Count future automatically assigned router addresses
    for router in routers.values():
        for interface in router["interfaces"]:
            if "address" not in interface:
                required_ip_capacity[interface["network"]] += 1

    # Count future automatically generated machine addresses
    for net_id, network in networks.items():
        if network["role"] == "client":
            required_ip_capacity[net_id] += network["num_clients"]

        elif network["role"] == "server":
            required_ip_capacity[net_id] += network["num_servers"]

    # Available address space
    for net_id, network in networks.items():
        subnet = network["subnet"]

        available = subnet.num_addresses

        # Subtract network and broadcast addresses for subnets (/0 to /30)
        if subnet.prefixlen < 31:
            available -= 2

        logger.debug(
            "Network %s capacity: required=%d, available=%d",
            net_id,
            required_ip_capacity[net_id],
            available,
        )
        
        # Check if the required IP capacity exceeds the available addresses
        if required_ip_capacity[net_id] > available:
            raise ValueError(
                f"Insufficient IP addresses in {net_id}: "
                f"{required_ip_capacity[net_id]} required, "
                f"{available} available"
            )
        logger.debug(
            "Network %s remaining IP capacity: %d",
            net_id,
            available - required_ip_capacity[net_id],
        )

# Machine ID validation ---

def validate_machine_ids(networks: dict,routers: dict ) -> None:
    # We initialize the set with the already stablished router/firewall/load balancer IDs to avoid conflicts with automatically generated machine IDs.
    machine_ids = set(routers)

    for network in networks.values():
        role = network["role"]

        if role == "client":
            id_base = network["client_id_base"]
            count = network["num_clients"]

        elif role == "server":
            id_base = network["server_id_base"]
            count = network["num_servers"]

        else:
            continue

        # We compare each ID that will be automatically generated with the already known ones
        for index in range(1, count + 1):
            machine_id = f"{id_base}{index}"
            
            # Valid machine ID: Alphanumeric characters, dashes, and underscores
            if not re.fullmatch(
                r"[a-zA-Z0-9_-]+", machine_id
            ):
                raise ValueError(
                    f"Invalid machine ID: {machine_id}"
                )

            # ID is not already used by another machine
            if machine_id in machine_ids:
                raise ValueError(
                    f"Duplicate machine ID: {machine_id}"
                )

            machine_ids.add(machine_id)
            logger.debug(
                "Validated generated machine ID: %s (role=%s)",
                machine_id,
                role,
            )
    logger.debug("Total virtual machines: %d", len(machine_ids))
