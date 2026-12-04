import argparse
import logging
from pathlib import Path

from auto_p2.virtualization.scenario import Scenario

logger = logging.getLogger(__name__)

def register(subparsers: argparse._SubParsersAction, common_arguments_parser: argparse.ArgumentParser) -> None:
    parser = subparsers.add_parser(
        "define",
        help="Define the virtual machine scenario.",
        description="Create the scenario's VMs (.qcow2 difference images and XML specifications) and virtual bridges for the scenario's LANs.",
        parents=[common_arguments_parser]
    )

    parser.set_defaults(handler=execute)


def execute(args: argparse.Namespace, scenario: Scenario) -> int:
    logger.info("Defining scenario...")
    scenario.define(
        base_image=args.base_image,
        xml_template=args.xml_template
    )

    return 0