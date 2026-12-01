import argparse
import logging

logger = logging.getLogger(__name__)

def register(subparsers: argparse._SubParsersAction, common_arguments_parser: argparse.ArgumentParser) -> None:
    parser = subparsers.add_parser(
        "define",
        help="Define the virtual machine scenario.",
        description="Create the scenario's VMs (.qcow2 difference images and XML specifications) and virtual bridges for the scenario's LANs.",
        parents=[common_arguments_parser]
    )

    parser.set_defaults(handler=execute)


def execute(args: argparse.Namespace) -> int:
    print("Defining scenario...")

    return 0