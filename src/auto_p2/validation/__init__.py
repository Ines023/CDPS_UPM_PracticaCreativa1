from .workspace import validate_workspace
from .config import validate_config
from .dependencies import validate_dependencies
from .scenario_schema import validate_scenario

__all__ = [
    validate_workspace,
    validate_config,
    validate_dependencies,
    validate_scenario,
]

# TODO: Add more validation functions to check the contents of the XML. It currently works trusting user input.