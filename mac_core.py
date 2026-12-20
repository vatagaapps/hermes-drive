"""Private, line-delimited JSON protocol for the AppKit process. No network listener."""
from datetime import datetime
import re
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from cloud import Cloud
from drive import Drive, PROFILE, fuse_t_available, scan, unmount
import language
from language import tr
from portal_auth import sign_in, list_agents, agent_origin
from profiles import Profiles, key_locked, login_item, AGENT


def file_rows(rows):
    # rclone uses RFC 3339 with up to nine fractional digits. Cloud returns
    # local ISO time. Normalize both before sorting, retaining the display text.
    for row in rows:
        value = row.get("ModTime") or ""
        if value:
            stamp = re.sub(r"[.](\d+)", lambda m: "." + m[1][:6].ljust(6, "0"), value)
            try:
                row["ModifiedAt"] = datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
            except (ValueError, OverflowError, OSError):
                pass
    return rows


class Core:
    def __init__(self, path=PROFILE):
        self.store = Profiles(path)
        language.language = self.store.language
        self.mounts = {}
        self.current = None
        self.drive = None

    def state(self):
        store = self.store
        for key, (_, proc, log) in list(self.mounts.items()):
            if proc.poll() is not None:
                log.close()
                del self.mounts[key]
        return dict(servers=[dict(p, id=k, mounted=k in self.mounts, default=k == store.default)
                             for k, p in store.servers.items()],
                    startup=store.startup(), auto=store.auto, favorites=store.favorites,
                    login=AGENT.exists(), language=store.language, languages=language.LANGUAGES,
                    fuse=fuse_t_available(), current=self.current)

    def connect(self, args):
        key = args.get("id")
        old = self.store.servers.get(key, {})
        p = args.get("profile", old).copy()
        if key in self.mounts:
            drive = self.mounts[key][0]
            rows = drive.listing([])
        elif p.get("cloud"):
            origin = agent_origin(p["host"])
            if not origin:
                raise ValueError(tr("Check the host and port"))
            key = next((k for k, v in self.store.servers.items()
                        if v.get("cloud") and v["host"] == origin), None)
            drive = Cloud(origin, restore="profile" not in args)
            rows = drive.connect()
            p.update(host=origin, root=drive.root)
        else:
            if not all(p.get(s) for s in ("host", "user", "port", "root", "target")):
                raise ValueError(tr("Enter the host, port, username and paths"))
            if p["mode"] == 1 and "password" not in args and key_locked(p["key"]):
                return dict(prompt=tr("Key passphrase"))
            if p["mode"] == 0 and "password" not in args:
                return dict(prompt=tr("Password"))
            if "profile" in args:
                pin, fingerprint = scan(p["host"], p["port"])
                if (old.get("host"), old.get("port")) == (p["host"], p["port"]):
                    if pin != old["pin"]:
                        raise ValueError(tr("Server key changed. Connection blocked."))
                elif args.get("trust") != pin:
                    return dict(trust=pin, question=tr("Verify this fingerprint with the administrator of {}\n\n{}\n\nTrust this key?").format(p["host"], fingerprint))
                p["pin"] = pin
            drive = Drive(p, args.get("password", ""))
            rows = drive.listing([])
        if "profile" in args:
            key = self.store.put(key, p)
        if args.get("mount"):
            return self.mount(key, drive)
        self.current, self.drive = key, drive
        return dict(rows=file_rows(rows), warning=str(getattr(drive, "storage_error", None) or ""))

    def mount(self, key, drive):
        if not fuse_t_available():
            raise RuntimeError(tr("Install FUSE-T from the developer’s website and click Check again."))
        target = Path(drive.profile["target"]).resolve()
        for other, _, _ in self.mounts.values():
            path = Path(other.profile["target"]).resolve()
            if target == path or path in target.parents or target in path.parents:
                raise ValueError(tr("Choose a separate folder for each drive."))
        log = tempfile.TemporaryFile()
        proc = drive.mount(drive.profile["target"], log)
        for _ in range(150):
            if proc.poll() is not None:
                break
            if os.path.ismount(target):
                self.mounts[key] = (drive, proc, log)
                return {}
            time.sleep(.1)
        if proc.poll() is None:
            unmount(proc, drive.profile["target"])
        log.seek(0)
        error = log.read().decode(errors="replace")[-800:]
        log.close()
        raise RuntimeError(error or tr("Connection failed"))

    def handle(self, a):
        op = a["op"]
        key = a.get("id")
        store = self.store
        if op == "state":
            return {}
        if op == "settings":
            if a["login"] != AGENT.exists():
                login_item(a["login"])
            store.language = language.language = a["language"]
            store.auto, store.favorites = a["auto"], a["favorites"]
            store.save()
        elif op == "agents":
            return dict(agents=[dict(name=n, host=agent_origin(url)) for n, url in list_agents(sign_in())])
        elif op == "connect":
            return self.connect(a)
        elif op == "mount":
            if key not in self.mounts and key == self.current:
                return self.mount(key, self.drive)
            if key not in self.mounts:
                return self.connect(dict(a, mount=True))
        elif op == "unmount":
            drive, proc, log = self.mounts[key]
            unmount(proc, drive.profile["target"])
            log.close()
            del self.mounts[key]
        elif op == "disconnect":
            if isinstance(self.drive, Cloud):
                self.drive.close()
            self.drive = self.current = None
        elif op in ("favorite", "default", "rename", "remove"):
            p = store.servers[key]
            if op == "favorite":
                p["favorite"] = not p["favorite"]
            elif op == "default":
                store.default = key
            elif op == "rename":
                p["name"] = a["name"]
            elif key not in self.mounts:
                if p.get("cloud"):
                    from mac_keychain import session
                    session(p["host"], remove=True)
                store.remove(key)
                return {}
            store.save()
        else:
            parts = a["parts"]
            if op == "list":
                return dict(rows=file_rows(self.drive.listing(parts)))
            if op == "mkdir":
                name = a["name"]
                if not name.strip() or name in (".","..") or any(c in name for c in "/\\\0"):
                    raise ValueError(tr("Invalid filename"))
                if any(r["Name"] == name for r in self.drive.listing(parts)):
                    raise FileExistsError(tr("A file or folder with this name already exists on the server"))
                self.drive.mkdir(parts + [name])
            elif op in ("upload", "download", "delete", "rmdir"):
                errors = []
                for entry in a["entries"]:
                    name = entry["name"]
                    try:
                        if op == "rmdir":
                            self.drive.remove_folder(parts + [name])
                        elif op == "delete":
                            self.drive.delete(parts + [name])
                        else:
                            self.drive.transfer(parts + [name], entry["local"], op == "upload")
                    except Exception as exc:
                        errors.append(name + " — " + str(exc))
                if errors:
                    return dict(warning="\n".join(errors))
            else:
                raise ValueError(tr("Operation failed"))
        return {}


def main():
    core = Core()
    for line in sys.stdin:
        try:
            result = core.handle(json.loads(line))
        except Exception as exc:
            result = dict(error=str(exc) or tr("Operation failed"))
        print(json.dumps(dict(result, **core.state())), flush=True)
    for drive, proc, log in core.mounts.values():
        unmount(proc, drive.profile["target"])
        log.close()


if __name__ == "__main__":
    main()
