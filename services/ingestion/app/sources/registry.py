from .demo import DemoSource
from .fma import FmaSource
from .internet_archive import InternetArchiveSource, SerbianArchiveSource
from .jamendo import JamendoSource
from .local import LocalDirSource

SOURCES = {cls.name: cls for cls in (DemoSource, InternetArchiveSource, SerbianArchiveSource, JamendoSource, FmaSource, LocalDirSource)}


def get_source(name: str, **kwargs):
    if name not in SOURCES:
        raise KeyError(f"Nepoznat izvor: {name}")
    return SOURCES[name](**kwargs)
