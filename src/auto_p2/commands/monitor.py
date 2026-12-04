import argparse

from auto_p2.virtualization.scenario import Scenario


def register(
    subparsers: argparse._SubParsersAction,
    common_arguments_parser: argparse.ArgumentParser,
) -> None:
    parser = subparsers.add_parser(
        "monitor",
        help="Monitor the virtual machine scenario.",
        description="Display the current state of scenario VMs and networks.",
        parents=[common_arguments_parser],
    )

    parser.add_argument(
        "--interval",
        type=float,
        default=2.0,
        help="Refresh interval in seconds (default: 2).",
    )

    parser.set_defaults(handler=execute)


def execute(args: argparse.Namespace, scenario: Scenario) -> int:
    if not 0 < args.interval < float("inf"):
        raise ValueError("Refresh interval must be positive and finite.")

    scenario.monitor(args.interval)

    return 0