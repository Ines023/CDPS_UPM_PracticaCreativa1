import argparse
import sys
import os

from auto_p2.commands import define, start, stop, undefine

def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="auto_p2",
        description="Manage a virtual test scenario for a load balancer.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=format_epilogue(),
    )
    subparsers = parser.add_subparsers(
        title="commands",
        dest="command",
        required=True,
    )
    
    define.register(subparsers)
    start.register(subparsers)
    stop.register(subparsers)
    undefine.register(subparsers)

    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="enable verbose output",
    )
    return parser
    
def format_epilogue():
    # Color only when output is a terminal and NO_COLOR is not set
    use_color = sys.stdout.isatty() and "NO_COLOR" not in os.environ

    blue_bold = "\033[1;34m" if use_color else ""
    green_bold = "\033[1;32m" if use_color else ""
    reset = "\033[0m" if use_color else ""
    epilog = "\n".join(
        (
            f"{blue_bold}config file:{reset}",
            "This program requires a configuration file named 'auto_p2.json' in the current directory.",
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

    return args.handler(args)