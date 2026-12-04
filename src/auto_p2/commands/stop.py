import argparse
import logging

from auto_p2.virtualization.scenario import Scenario

logger = logging.getLogger(__name__)

def register(subparsers: argparse._SubParsersAction, common_arguments_parser: argparse.ArgumentParser) -> None:
    parser = subparsers.add_parser(
        "stop",
        help="Stop the virtual machine scenario.",
        description="Stop one or all scenario VMs without removing them.",
        parents=[common_arguments_parser]
    )
    parser.add_argument(
        "machine_id",
        nargs="?",
        default=None,
        help="ID of the virtual machine (default: all machines)",
    )
    parser.set_defaults(handler=execute)


def execute(args: argparse.Namespace, scenario: Scenario) -> int:
    scenario.stop(args.machine_id)

    return 0