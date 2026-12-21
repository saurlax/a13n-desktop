"""Load precompiled code while keeping bundled packages on the filesystem."""

import sys
from importlib.machinery import (
    BYTECODE_SUFFIXES,
    EXTENSION_SUFFIXES,
    SOURCE_SUFFIXES,
    ExtensionFileLoader,
    FileFinder,
    SourceFileLoader,
    SourcelessFileLoader,
)
from importlib.util import cache_from_source, spec_from_file_location
from io import open_code
from os import path
from zipfile import ZipFile


ARCHIVE_NAME = "a13n-python.zip"


class ArchivedSourceLoader(SourceFileLoader):
    def __init__(self, fullname, filename, archive, bytecode):
        super().__init__(fullname, filename)
        self.archive = archive
        self.bytecode = bytecode

    def path_stats(self, filename):
        # The packaged bytecode is hash-based. No source stat is needed to
        # load it, and SourceFileLoader still sets the real traceback filename.
        return {"mtime": 0, "size": 0}

    def get_data(self, filename):
        if filename == cache_from_source(self.path):
            return self.archive.read(self.bytecode)
        return super().get_data(filename)


class BundledFileFinder(FileFinder):
    def __init__(self, directory, archive, entries, prefix):
        super().__init__(
            directory,
            (ExtensionFileLoader, EXTENSION_SUFFIXES),
            (SourceFileLoader, SOURCE_SUFFIXES),
            (SourcelessFileLoader, BYTECODE_SUFFIXES),
        )
        self.archive = archive
        self.entries = entries
        self.prefix = prefix

    def find_spec(self, fullname, target=None):
        name = fullname.rpartition(".")[2]
        package = f"{self.prefix}{name}/__init__.pyc"
        module = f"{self.prefix}{name}.pyc"
        if package in self.entries:
            bytecode = package
            source = path.join(self.path, name, "__init__.py")
        elif module in self.entries:
            bytecode = module
            source = path.join(self.path, name + ".py")
        else:
            return super().find_spec(fullname, target)
        loader = ArchivedSourceLoader(fullname, source, self.archive, bytecode)
        return spec_from_file_location(fullname, source, loader=loader)


def install(site_dir):
    if sys.flags.optimize:
        return
    library = path.dirname(site_dir)
    filename = path.join(library, ARCHIVE_NAME)
    if not path.isfile(filename):
        return
    archive = ZipFile(open_code(filename))
    entries = frozenset(archive.namelist())
    library_key = path.normcase(library)

    def bundled_location(directory):
        key = path.normcase(path.abspath(directory))
        return key == library_key or key.startswith(library_key + path.sep)

    def path_hook(directory):
        if not bundled_location(directory):
            raise ImportError
        relative = path.relpath(directory, library)
        prefix = "" if relative == "." else relative.replace(path.sep, "/") + "/"
        return BundledFileFinder(directory, archive, entries, prefix)


    sys.path_hooks.insert(0, path_hook)
    # site has already imported modules by the time it processes this .pth.
    for directory in tuple(sys.path_importer_cache):
        if bundled_location(directory):
            sys.path_importer_cache.pop(directory)
