"""Modules imported on first use, so a command pays only for what it runs.

``importlib.util.LazyLoader`` is unsuitable: before Python 3.12 it is not thread-safe, and doctor and
bootstrap use worker threads. Here first use is an ordinary import under the import lock.
"""
from importlib import import_module


class LazyModule:
    """Stands in for a module; reads and writes of its attributes reach the real one."""

    def __init__(self, name: str) -> None:
        self.__dict__["_name"] = name

    def __getattr__(self, attribute: str):
        return getattr(import_module(self._name), attribute)

    def __setattr__(self, attribute: str, value) -> None:
        setattr(import_module(self._name), attribute, value)
