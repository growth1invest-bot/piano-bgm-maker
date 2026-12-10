"""Identity and state boundaries for supported BGM channels."""

from base64 import urlsafe_b64encode
from dataclasses import dataclass
import os
import re

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

REPO = "growth1invest-bot/piano-bgm-maker"


@dataclass(frozen=True)
class ChannelProfile:
    slug: str
    handle: str
    state_ref: str

    def state_key(self, env):
        key = env.get("BGM_STATE_KEY")
        if key:
            return key
        if env.get("BGM_OAUTH_MODE", "web") not in ("", "web"):
            raise ValueError("Desktop OAuth requires an independent BGM state key")
        secret = env.get("BGM_STATE_KEY_SOURCE") or env.get("BGM_OAUTH_CLIENT_SECRET", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{24,}", secret):
            raise ValueError("Web OAuth requires a dedicated confidential client secret")
        raw = HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                   info=f"{REPO}/{self.slug}/fernet-state/v1".encode()).derive(secret.encode())
        return urlsafe_b64encode(raw).decode()

    def bind(self, state, youtube):
        identity = {"profile": self.slug, "channel_id": youtube.expected}
        current = state.data.get("channel_identity")
        if current and current != identity:
            raise RuntimeError("Encrypted operations state is bound to a different profile or channel")
        if not current:
            for job in state.data["jobs"].values():
                if job.get("video_id"):
                    youtube.video(job["video_id"])
                elif job.get("upload_url"):
                    raise RuntimeError("Resolve the unbound legacy upload before migrating credentials")
            state.data["channel_identity"] = identity
            state.save()


PROFILES = {
    "5am-studio": ChannelProfile("5am-studio", "5amstudio_music", "refs/heads/bgm-operations-state"),
}


def active_profile():
    slug = os.environ.get("BGM_PROFILE")
    if slug:
        if slug not in PROFILES:
            raise ValueError("Unknown BGM channel profile")
        return PROFILES[slug]
    return None
