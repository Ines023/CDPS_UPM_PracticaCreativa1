import argparse
import sys
import os
from pathlib import Path
import subprocess
from lxml import etree
import logging
from importlib.resources import files, as_file

from auto_p2.commands import define, start, stop, undefine, console, monitor
from auto_p2.logger import init_log
from auto_p2.validation import validate_workspace, validate_config, validate_dependencies, validate_scenario
from auto_p2.virtualization.scenario import Scenario

#TODO: Firewall rules
#TODO: Allow user to use files from other directories, passing them as arguments.
DEFAULT_BASE_IMAGE = Path("cdps-vm-base-pc1.qcow2")
DEFAULT_VM_TEMPLATE = Path("plantilla-vm-pc1.xml")
DEFAULT_CONFIG_FILE = Path("auto-p2.json")
EXECUTABLE_DEPENDENCIES = (
    "qemu-img",
    "ovs-vsctl",
    "virsh",
    "genisoimage",
    "xterm",
    "ifconfig",
    "ip",
)
PCREATIVA_SCENARIO_FILE = files("auto_p2.scenario_templates").joinpath("pc-scenario.yaml")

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
    console.register(subparsers, common_arguments_parser)
    monitor.register(subparsers, common_arguments_parser)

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
            "   - cdps-vm-base-pc1.qcow2: Base image for VMs.",
            "   - auto-p2.json: Configuration file.",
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

    try:
        validate_workspace(
            base_image=DEFAULT_BASE_IMAGE,
            vm_template=DEFAULT_VM_TEMPLATE,
            config_file=DEFAULT_CONFIG_FILE,
        )
        config = validate_config(DEFAULT_CONFIG_FILE)
        # verbose counts more than debug in the config file if true
        if config["debug"] and not args.verbose:
            logger.setLevel(logging.DEBUG)
            logger.info("Debug mode enabled from configuration file.")
        
        validate_dependencies(EXECUTABLE_DEPENDENCIES)
        with as_file(PCREATIVA_SCENARIO_FILE) as scenario_path:
            scenario_description = validate_scenario(scenario_path, config)
        
        scenario = Scenario(scenario_description)
        
        args.base_image = DEFAULT_BASE_IMAGE
        args.xml_template = DEFAULT_VM_TEMPLATE
        return args.handler(args, scenario)
    except KeyboardInterrupt:
        logger.warning("Operation interrupted.")
        return 130
    
    except (
        OSError,
        ValueError,
        RuntimeError,
        subprocess.CalledProcessError,
        etree.XMLSyntaxError,
    ) as exc:
        logger.error("%s", exc)
        logger.debug("Exception details:", exc_info=True)
        return 1

    except Exception:
        logger.error("An unexpected error occurred.")
        if args.verbose:
            logger.exception("Exception details:")
        return 1

