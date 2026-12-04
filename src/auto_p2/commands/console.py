import argparse
import logging

from auto_p2.virtualization.scenario import Scenario

logger = logging.getLogger(__name__)


def register(
    subparsers: argparse._SubParsersAction,
    common_arguments_parser: argparse.ArgumentParser,
) -> None:
    parser = subparsers.add_parser(
        "console",
        help="Open virtual machine consoles.",
        description="Open the console of one or all active scenario VMs.",
        parents=[common_arguments_parser],
    )

    parser.add_argument(
        "machine_id",
        nargs="?",
        default=None,
        help="ID of the virtual machine (default: all active machines).",
    )

    parser.set_defaults(handler=execute)


def execute(args: argparse.Namespace, scenario: Scenario) -> int:
    scenario.console(args.machine_id)

    return 0