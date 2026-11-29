"""Legacy import compatibility shim for Vactior Studio."""
from __future__ import annotations

import importlib
import importlib.abc
import importlib.util
import sys
import aevora_studio


class _VactiorAliasFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname == "upsc_studio" or fullname.startswith("upsc_studio."):
            target_name = "aevora_studio" + fullname[len("upsc_studio"):]
            spec = importlib.util.find_spec(target_name)
            if spec is not None:
                return importlib.util.spec_from_loader(
                    fullname,
                    _VactiorAliasLoader(target_name),
                    is_package=spec.submodule_search_locations is not None,
                )
        return None


class _VactiorAliasLoader(importlib.abc.Loader):
    def __init__(self, target_name: str):
        self.target_name = target_name

    def create_module(self, spec):
        mod = importlib.import_module(self.target_name)
        sys.modules[spec.name] = mod
        return mod

    def exec_module(self, module):
        pass


if not any(isinstance(f, _VactiorAliasFinder) for f in sys.meta_path):
    sys.meta_path.insert(0, _VactiorAliasFinder())

__all__ = getattr(aevora_studio, "__all__", [])
