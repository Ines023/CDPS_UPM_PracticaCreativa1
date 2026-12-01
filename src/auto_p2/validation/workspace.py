import logging
from pathlib import Path
import json
import subprocess
from lxml import etree

logger = logging.getLogger(__name__)


def validate_file(path: Path) -> None:
    """Check that a required file exists and is a regular file."""

    logger.debug("Checking if file exists: %s", path)

    if not path.exists():
        raise FileNotFoundError(f"Required file not found: {path}")

    if not path.is_file():
        raise ValueError(f"Expected a regular file: {path}")

    logger.debug("File found.")

def validate_base_image(path: Path) -> None:
    logger.debug("Validating base image format: %s", path)
    result = subprocess.run(
        ["qemu-img", "info", "--output=json", str(path.resolve())],
        capture_output=True,
        text=True,
        check=True,
    )

    info = json.loads(result.stdout)

    if info.get("format") != "qcow2":
        raise ValueError(f"Expected a QCOW2 image: {path}")
    logger.debug("Format validated.")

def validate_vm_template(path: Path) -> None:

    logger.debug("Validating VM template: %s", path)
    etree.parse(str(path))
    # Will raise an XMLSyntaxError if the XML is not well-formed
    logger.debug("Syntax validated successfully.")

def validate_json(path: Path) -> None:
    with path.open("r", encoding="utf-8") as file:
        json.load(file)
        # Will raise a JSONDecodeError if the JSON is not valid

def validate_workspace(
    base_image: Path,
    vm_template: Path,
    config_file: Path,
) -> None:
    """Validate the required workspace files."""

    logger.debug("Validating workspace.")

    for path in (base_image, vm_template, config_file):
        validate_file(path)

    validate_base_image(base_image)
    validate_vm_template(vm_template)
    validate_json(config_file)
    
    logger.info("Workspace validation successful.")