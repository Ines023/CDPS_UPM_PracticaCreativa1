import argparse

def register(subparsers) -> None:
    parser = subparsers.add_parser(
        "start",
        help="Start the virtual machine scenario.",
        description="Start all scenario VMs and display their consoles.",
    )

    parser.set_defaults(handler=execute)


def execute(args: argparse.Namespace) -> int:
    print("Starting scenario...")

    return 0