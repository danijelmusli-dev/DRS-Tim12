"""Model registry (T-0.12, owner C4): imports every ``app/<module>/models.py`` so all tables are in ``db.metadata``.

Alembic autogenerate and ``db.create_all`` only see models whose module has been imported. ``create_app`` calls
``register_models``, so a model is registered as soon as its module's ``models.py`` exists; nobody edits this file or
imports models from ``routes.py`` just to make them visible.
"""

import importlib
import importlib.util
import pkgutil
from types import ModuleType

import app as app_package

MODELS_MODULE = "models"


def model_module_names() -> list[str]:
    """Dotted names of every ``app.<module>.models`` that exists, sorted (deterministic import order)."""
    names = []
    for package in pkgutil.iter_modules(app_package.__path__, prefix=f"{app_package.__name__}."):
        if package.ispkg and importlib.util.find_spec(f"{package.name}.{MODELS_MODULE}") is not None:
            names.append(f"{package.name}.{MODELS_MODULE}")
    return sorted(names)


def register_models() -> list[ModuleType]:
    """Import every module's ``models.py``. Foreign keys are declared by table name, so the order does not matter."""
    return [importlib.import_module(name) for name in model_module_names()]
