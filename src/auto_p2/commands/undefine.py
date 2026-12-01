import argparse


def register(subparsers) -> None:
    parser = subparsers.add_parser(
        "undefine",
        help="Undefine the virtual machine scenario.",
        description="Remove the scenario VMs, virtual networks, and generated files.",
    )

    parser.set_defaults(handler=execute)


def execute(args: argparse.Namespace) -> int:
    print("Undefining scenario...")

    return 0