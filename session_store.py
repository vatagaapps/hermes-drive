"""Store agent tokens in the current user's platform credential store."""
import json
import sys
import subprocess


def linux_session(origin, value, remove):
    action = "clear" if remove else "lookup" if value is None else "store"
    command = ["secret-tool", action]
    if action == "store":
        command.append("--label=Hermes Drive")
    command.extend(["application", "hermes-drive", "agent", origin])
    try:
        result = subprocess.run(command, input=json.dumps(value) if action == "store" else "",
                                capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        raise OSError("Secret Service timed out") from exc
    if result.returncode:
        if action != "store" and result.returncode == 1 and not result.stderr.strip():
            return None
        raise OSError(result.stderr.strip() or "Secret Service unavailable")
    if action == "lookup":
        data = json.loads(result.stdout)
        return data if isinstance(data, dict) else None


def session(origin, value=None, *, remove=False):
    if sys.platform == "darwin":
        from mac_keychain import session as keychain
        return keychain(origin, value, remove=remove)
    if sys.platform.startswith("linux"):
        return linux_session(origin, value, remove)
    if sys.platform != "win32":
        return None

    import win32cred
    import pywintypes

    target = "HermesDrive:" + origin
    kind = win32cred.CRED_TYPE_GENERIC
    try:
        if remove:
            win32cred.CredDelete(target, kind, 0)
        elif value is not None:
            blob = json.dumps(value).encode()
            if len(blob) > 2560:
                raise OSError("Windows Credential Manager: session too large")
            win32cred.CredWrite(dict(Type=kind, TargetName=target, UserName="Hermes Drive",
                                     CredentialBlob=blob, Persist=win32cred.CRED_PERSIST_LOCAL_MACHINE), 0)
        else:
            return json.loads(win32cred.CredRead(target, kind, 0)["CredentialBlob"])
    except pywintypes.error as exc:
        if exc.winerror != 1168 or value is not None:
            raise OSError(exc.winerror, "Windows Credential Manager") from exc
