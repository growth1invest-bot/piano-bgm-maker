"""One-time owner setup. Never prints OAuth credentials or the state key."""

import argparse
import os
import subprocess
from pathlib import Path

import requests
from cryptography.fernet import Fernet
from google_auth_oauthlib.flow import InstalledAppFlow

from bgm.profile import PROFILES, REPO
from bgm.youtube import BGM_SCOPES, YouTube


def gh_set(kind, name, value, profile):
    subprocess.run(["gh", kind, "set", name, "--repo", REPO, "--env", profile.slug], input=value,
                   text=True, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("desktop_client_json")
    parser.add_argument("--profile", choices=PROFILES, default="5am-studio")
    parser.add_argument("--channel")
    parser.add_argument("--exclude", required=True)
    parser.add_argument("--init-state", action="store_true", help="Create the state key only for a new installation")
    parser.add_argument("--state-key-file", type=Path)
    args = parser.parse_args()
    if args.init_state != bool(args.state_key_file):
        parser.error("--init-state and --state-key-file must be supplied together")
    profile = PROFILES[args.profile]
    flow = InstalledAppFlow.from_client_secrets_file(args.desktop_client_json, scopes=BGM_SCOPES)
    credentials = flow.run_local_server(port=0, access_type="offline", prompt="consent",
                                        authorization_prompt_message="Complete Google consent in the browser.")
    session = requests.Session()
    session.headers["Authorization"] = "Bearer "+credentials.token
    yt = YouTube(session, args.channel, args.exclude, handle=profile.handle)
    print(f"OAuth target verified: {yt.channel['snippet']['title']} ({yt.expected})")
    if args.init_state:
        result = subprocess.run(["git", "ls-remote", "--exit-code", f"https://github.com/{REPO}.git",
                                 profile.state_ref], capture_output=True, check=False)
        if result.returncode != 2:
            raise RuntimeError("Cannot initialize the state key when state exists or GitHub is unreachable")
    if not credentials.refresh_token or not credentials.client_id or not credentials.client_secret:
        raise RuntimeError("Google did not issue the required offline credentials")
    gh_set("variable", "BGM_CHANNEL_OAUTH_MODE", "desktop", profile)
    gh_set("variable", "BGM_CHANNEL_ID", yt.expected, profile)
    gh_set("variable", "BGM_CHANNEL_EXCLUDED_ID", args.exclude, profile)
    gh_set("variable", "BGM_CHANNEL_CLIENT_ID", credentials.client_id, profile)
    gh_set("secret", "BGM_CHANNEL_CLIENT_SECRET", credentials.client_secret, profile)
    gh_set("secret", "BGM_CHANNEL_REFRESH_TOKEN", credentials.refresh_token, profile)
    if args.init_state:
        path = args.state_key_file.expanduser().resolve()
        if Path.cwd().resolve() in path.parents:
            raise ValueError("The recovery key must be outside the repository")
        if path.is_file():
            key = path.read_text().strip()
            Fernet(key.encode())
        else:
            key = Fernet.generate_key().decode()
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
                file.write(key+"\n")
        gh_set("secret", "BGM_CHANNEL_STATE_KEY", key, profile)
    print("GitHub configuration is installed. Publication switches were left unchanged.")


if __name__ == "__main__":
    main()
