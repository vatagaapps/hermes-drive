"""Store a single native session per agent using macOS Security.framework."""
import ctypes as ct
import json

SERVICE = b"app.hermesdrive.desktop.cloud"
MISSING = -25300
P = ct.c_void_p
U = ct.c_uint32
S = ct.CDLL("/System/Library/Frameworks/Security.framework/Security")
CF = ct.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
CF.CFRelease.argtypes = [P]
CF.CFRelease.restype = None
S.SecKeychainFindGenericPassword.argtypes = [P, U, P, U, P, P, P, P]
S.SecKeychainAddGenericPassword.argtypes = [P, U, P, U, P, U, P, P]
S.SecKeychainItemModifyAttributesAndData.argtypes = [P, P, U, P]
S.SecKeychainItemFreeContent.argtypes = [P, P]
S.SecKeychainItemDelete.argtypes = [P]


def check(status):
    if status:
        raise OSError(status, "macOS Keychain")


def session(origin, value=None, *, remove=False):
    account = origin.encode()
    key = (None, len(SERVICE), SERVICE, len(account), account)
    size, data, item = U(), P(), P()
    payload = json.dumps(value).encode() if value is not None else None
    status = S.SecKeychainFindGenericPassword(*key, ct.byref(size), ct.byref(data), ct.byref(item))
    if status == MISSING:
        if payload:
            check(S.SecKeychainAddGenericPassword(*key, len(payload), payload, None))
        return None
    check(status)
    try:
        if remove:
            check(S.SecKeychainItemDelete(item))
        elif payload:
            check(S.SecKeychainItemModifyAttributesAndData(item, None, len(payload), payload))
        else:
            return json.loads(ct.string_at(data, size.value))
    finally:
        S.SecKeychainItemFreeContent(None, data)
        CF.CFRelease(item)
