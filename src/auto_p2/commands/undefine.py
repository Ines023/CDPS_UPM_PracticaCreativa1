import argparse
import logging

from auto_p2.virtualization.scenario import Scenario

logger = logging.getLogger(__name__)

def register(subparsers: argparse._SubParsersAction, common_arguments_parser: argparse.ArgumentParser) -> None:
    parser = subparsers.add_parser(
        "undefine",
        help="Undefine the virtual machine scenario.",
        description="Remove the scenario VMs, virtual networks, and generated files.",
        parents=[common_arguments_parser]
    )

    parser.set_defaults(handler=execute)


def execute(args: argparse.Namespace, scenario: Scenario) -> int:
    print("Undefining scenario...")
    scenario.undefine()

    return 0