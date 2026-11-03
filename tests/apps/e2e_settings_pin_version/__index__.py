from blu import client
from blu.html import div, p

__client__ = True


def __page__():
    return MyClientElement


@client
def MyClientElement():
    import abc
    import argparse
    import cbor2
    import errno
    import fnmatch
    import gzip
    import unittest
    import xmltok

    return div[
        p[f"fnmatch={fnmatch.__version__}"],
        p[f"abc={abc.__version__}"],
        p[f"cbor2={cbor2.__version__}"],
        p[f"errno={errno.__version__}"],
        p[f"gzip={gzip.__version__}"],
        p[f"unittest={unittest.__version__}"],
        p[f"argparse={argparse.__version__}"],
        p[f"xmltok={xmltok.__version__}"],
    ]
