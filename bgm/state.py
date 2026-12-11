"""Encrypted durable state. Every external transaction is checkpointed first."""

import json
import re
import subprocess
import time
from pathlib import Path

from cryptography.fernet import Fernet

TRANSIENT = re.compile(r"internal server error|\b(?:408|429|5\d\d)\b|timed? ?out|connection reset|"
                       r"remote end hung up|unexpected disconnect|could not resolve host|"
                       r"temporary failure|failed to connect|early EOF|HTTP/2 stream", re.I)


def push_checkpoint(command, ref, previous, commit, run):
    """Reconcile an ambiguous write and retry only the same leased commit."""
    for attempt in range(4):
        try:
            result = run(command)
        except subprocess.TimeoutExpired:
            result = None
        if result is not None and result.returncode == 0:
            return
        try:
            check = run(["ls-remote", "--refs", "origin", ref])
        except subprocess.TimeoutExpired:
            check = None
        if check is not None and check.returncode == 0:
            rows = check.stdout.splitlines()
            if len(rows) > 1 or (rows and rows[0].split()[1:] != [ref]):
                raise RuntimeError("Could not verify the remote state ref")
            remote = rows[0].split()[0] if rows else ""
            if remote == commit:
                return
            if remote != previous:
                raise RuntimeError("Remote state changed. Refusing to overwrite a different checkpoint.")
        elif check is not None and not TRANSIENT.search(check.stderr):
            raise RuntimeError("GitHub state ref could not be read. No further state writes attempted.")
        if result is not None and not TRANSIENT.search(result.stderr+"\n"+result.stdout):
            raise RuntimeError("GitHub refused the leased state checkpoint. No further state writes attempted.")
        if attempt != 3:
            time.sleep(2**attempt)
    raise RuntimeError("GitHub state checkpoint could not be confirmed after four attempts")


class State:
    def __init__(self, path, key, remote=False, remote_ref="refs/heads/bgm-operations-state"):
        self.path = Path(path)
        self.cipher = Fernet(key.encode())
        self.remote = remote
        self.remote_ref = remote_ref
        self.data = (json.loads(self.cipher.decrypt(self.path.read_bytes()))
                     if self.path.exists() else
                     {"version": 1, "jobs": {}, "analytics": {}, "production_reservations": {}})
        if self.data["version"] != 1:
            raise ValueError("Unrecognized operations state format")

    def save(self):
        path = self.path
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(self.cipher.encrypt(json.dumps(self.data, ensure_ascii=False).encode()))
        tmp.replace(path)
        if self.remote:
            self.publish()

    def publish(self):
        path = self.path
        cwd = path.parent

        def invoke(args, *, stdin=None, check=False):
            return subprocess.run(["git", *args], cwd=cwd, check=check, input=stdin, timeout=45,
                                  text=True, capture_output=True)

        def git(*args, stdin=None):
            return invoke(args, stdin=stdin, check=True).stdout.strip()

        # The new snapshot has no parent. Past analytics are not published through branch history.
        git("add", "--", path.name)
        tree = git("write-tree")
        commit = git("commit-tree", tree, stdin="Encrypted BGM operations state\n")
        ref = self.remote_ref
        old = git("rev-parse", "HEAD")
        previous = old if git("log", "-1", "--format=%s", old) == "Encrypted BGM operations state" else ""
        command = ["push", f"--force-with-lease={ref}:{previous}", "origin", f"{commit}:{ref}"]
        push_checkpoint(command, ref, previous, commit, invoke)
        git("reset", "--soft", commit)
