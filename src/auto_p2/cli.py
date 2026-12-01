import argparse
import sys
import os

from auto_p2.commands import define, start, stop, undefine
from auto_p2.logger import init_log

def create_parser() -> argparse.ArgumentParser:
    common_arguments_parser = argparse.ArgumentParser(add_help=False)
    common_arguments_parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="enable verbose output",
    )
    
    parser = argparse.ArgumentParser(
        prog="auto_p2",
        description="Manage a virtual test scenario for a load balancer.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=format_epilogue(),
        parents=[common_arguments_parser]
    )
    
    subparsers = parser.add_subparsers(
        title="commands",
        help="Use 'auto_p2 <command> -h' for more information on a specific command.",
        dest="command",
        required=True,
    )
    
    define.register(subparsers, common_arguments_parser)
    start.register(subparsers, common_arguments_parser)
    stop.register(subparsers, common_arguments_parser)
    undefine.register(subparsers, common_arguments_parser)

    return parser
    
def format_epilogue():
    # Color only when output is a terminal and NO_COLOR is not set
    use_color = sys.stdout.isatty() and "NO_COLOR" not in os.environ

    blue_bold = "\033[1;34m" if use_color else ""
    green_bold = "\033[1;32m" if use_color else ""
    reset = "\033[0m" if use_color else ""
    epilog = "\n".join(
        (
            f"{blue_bold}This program requires three files in the execution directory:{reset}",
            "   - plantilla-vm-pc1.xml: XML specification for VMs.",
            "   - cdps-vm-base-pc1.qcow2.bz2: Base image for VMs.",
            "   - auto_p2.json: Configuration file.",
            f"{blue_bold}config file:{reset}",
            f"The configuration file must be a valid JSON object with the following structure:{green_bold}",
            "  {",
            "    \"num_servers\": <integer between 1 and 5>",
            "  }",
            f"{reset}"
        )
    )
    return epilog

def main(argv: list[str] | None = None) -> int:
    parser = create_parser()
    args = parser.parse_args(argv)
    logger = init_log(verbose=args.verbose)
    
    logger.debug(f"Command-line arguments parsed successfully. Verbose mode: {'ON' if args.verbose else 'OFF'}")

    return args.handler(args)