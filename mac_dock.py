"""Change only this process's Dock presence, on the Cocoa main thread."""
from ctypes import CDLL, CFUNCTYPE, c_bool, c_char_p, c_long, c_void_p

objc = CDLL("/usr/lib/libobjc.A.dylib")
get_class = CFUNCTYPE(c_void_p, c_char_p)(("objc_getClass", objc))
selector = CFUNCTYPE(c_void_p, c_char_p)(("sel_registerName", objc))


def message(result, *args):
    # Fixed signatures are required for objc_msgSend on Apple Silicon.
    return CFUNCTYPE(result, c_void_p, c_void_p, *args)(("objc_msgSend", objc))


def application():
    return message(c_void_p)(get_class(b"NSApplication"), selector(b"sharedApplication"))


REGULAR = 0
ACCESSORY = 1


def policy():
    return message(c_long)(application(), selector(b"activationPolicy"))


def set_visible(visible):
    target = REGULAR if visible else ACCESSORY
    if policy() != target:
        return message(c_bool, c_long)(application(), selector(b"setActivationPolicy:"), target)
    return True
