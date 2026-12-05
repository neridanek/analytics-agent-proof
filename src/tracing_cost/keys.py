"""Langfuse keys come from the macOS keychain (service aap-langfuse), never from a file, env file or the repo."""

import subprocess

SERVICE = "aap-langfuse"
ACCOUNTS = {"public_key": "public-key", "secret_key": "secret-key", "base_url": "base-url"}
DEFAULT_BASE_URL = "https://cloud.langfuse.com"


def _security(account, run=subprocess.run):
    r = run(["security", "find-generic-password", "-s", SERVICE, "-a", account, "-w"],
            capture_output=True, text=True, check=False)  # fmt: skip
    return r.stdout.strip() if r.returncode == 0 else ""


def read_keys(run=subprocess.run):
    """public_key, secret_key and base_url from the keychain; raises when a key is missing."""
    out = {k: _security(a, run) for k, a in ACCOUNTS.items()}
    out["base_url"] = out["base_url"] or DEFAULT_BASE_URL
    missing = [a for k, a in ACCOUNTS.items() if not out[k]]
    if missing:
        raise RuntimeError(f"keychain service {SERVICE} has no item for account(s): {', '.join(missing)}")
    return out
