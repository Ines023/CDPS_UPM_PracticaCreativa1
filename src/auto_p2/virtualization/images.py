import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


def create_overlay(
    base_image: Path,
    output_image: Path,
) -> None:

    base_image = base_image.resolve()
    output_image = output_image.resolve()

    if not base_image.is_file():
        raise FileNotFoundError(base_image)

    if output_image.exists():
        raise FileExistsError(output_image)

    logger.debug(
        "Creating QCOW2 image: %s (backing image: %s)",
        output_image.name,
        base_image,
    )

    subprocess.run(
        [
            "qemu-img",
            "create",
            "-f", "qcow2",
            "-F", "qcow2",
            "-b", str(base_image),
            str(output_image),
        ],
        check=True,
    )

    logger.debug(
        "Image %s created successfully.",
        output_image.name,
    )