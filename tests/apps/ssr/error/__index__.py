from blu import client
from blu.html import p

__client__ = True


def __page__():
    return Broken


@client
def Broken():
    raise RuntimeError("Only renderable in the browser.")
    return p["unreachable"]
