"""Keep the Qt launcher independent of the HUI plugin import graph."""


def __getattr__(name: str):
    if name == "definition":
        from .plugin import definition

        return definition
    raise AttributeError(name)
