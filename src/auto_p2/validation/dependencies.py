import logging
import shutil

logger = logging.getLogger(__name__)


def validate_dependency(executable: str) -> None:

    if shutil.which(executable) is None:
        raise FileNotFoundError(
            f"Required executable not found: {executable}"
        )

def validate_dependencies(executables: tuple[str, ...]) -> None:
    logger.debug("Validating external dependencies: %s", executables)

    for executable in executables:
        validate_dependency(executable)

    logger.info("Dependency validation successful.")