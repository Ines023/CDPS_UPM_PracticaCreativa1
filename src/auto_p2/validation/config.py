import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def validate_config(path: Path) -> dict:
    """Load and validate the JSON configuration."""

    logger.debug("Loading configuration: %s", path)

    with path.open("r", encoding="utf-8") as file:
        config = json.load(file)

    if not isinstance(config, dict):
        raise ValueError("Configuration must be a JSON object.")

    logger.debug("Validating 'num_servers'.")

    if "num_servers" not in config:
        raise ValueError("Missing required field: 'num_servers'.")

    num_servers = config["num_servers"]

    if type(num_servers) is not int:
        raise ValueError("'num_servers' must be an integer.")

    if not 1 <= num_servers <= 5:
        raise ValueError("'num_servers' must be between 1 and 5.")

    logger.debug("Validating 'debug'.")

    debug = config.get("debug", False)

    if not isinstance(debug, bool):
        raise ValueError("'debug' must be a boolean.")

    config["debug"] = debug

    logger.info("Configuration validated successfully.")

    return config