"""Encrypted durable state. Every external transaction is checkpointed first."""

import json
import subprocess
from pathlib import Path

from cryptography.fernet import Fernet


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
        def git(*args, stdin=None):
            return subprocess.run(["git", *args], cwd=cwd, check=True, input=stdin,
                                  text=True, stdout=subprocess.PIPE).stdout.strip()

        # The new snapshot has no parent. Past analytics are not published through branch history.
        git("add", "--", path.name)
        tree = git("write-tree")
        commit = git("commit-tree", tree, stdin="Encrypted BGM operations state\n")
        key = self.remote_ref
        old = git("rev-parse", "HEAD")
        expected = "" if git("log", "-1", "--format=%s", old) != "Encrypted BGM operations state" else old
        git("push", f"--force-with-lease={key}:{expected}", "origin", f"{commit}:{key}")
        git("reset", "--soft", commit)
