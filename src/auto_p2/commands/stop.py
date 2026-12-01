import argparse


def register(subparsers) -> None:
    parser = subparsers.add_parser(
        "stop",
        help="Stop the virtual machine scenario.",
        description="Stop all scenario VMs without removing them.",
    )

    parser.set_defaults(handler=execute)


def execute(args: argparse.Namespace) -> int:
    print("Stop scenario...")

    return 0