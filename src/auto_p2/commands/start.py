import argparse
import logging

from auto_p2.virtualization.scenario import Scenario

logger = logging.getLogger(__name__)

def register(subparsers: argparse._SubParsersAction, common_arguments_parser: argparse.ArgumentParser) -> None:
    parser = subparsers.add_parser(
        "start",
        help="Start the virtual machine scenario.",
        description="Start all scenario VMs and display their consoles.",
        parents=[common_arguments_parser]
    )

    parser.set_defaults(handler=execute)



def execute(args: argparse.Namespace, scenario: Scenario) -> int:
    logger.info("Starting scenario...")
    # scenario.start()

    return 0