"""Masking of account and credential identifiers in everything that is logged, recorded or committed.

Removed: AWS account ids (inside ARNs, and next to the word account), access keys (AKIA / ASIA), Langfuse keys
(pk-lf- / sk-lf-), the Langfuse project id in `/project/<id>` paths, home paths under /Users/, e-mail addresses
outside the reserved example domains (RFC 2606), Snowflake hosts, organisation-account identifiers and account locators, and any exact value registered with `Masker.add`.
"""

import re

ARN_ACCOUNT_RE = re.compile(r"(arn:aws[a-z-]*:[a-z0-9-]+:[a-z0-9-]*:)(\d{12})(:)")
ACCOUNT_KV_RE = re.compile(r"(?i)(account[\w\s-]{0,12}?[\"']?\s*[:=]\s*[\"']?)(\d{12})(?!\d)")
ACCESS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")
LANGFUSE_KEY_RE = re.compile(r"\b[ps]k-lf-[A-Za-z0-9-]+")
LANGFUSE_PROJECT_RE = re.compile(r"(/project/)[A-Za-z0-9]{12,}")
USER_PATH_RE = re.compile(r"/Users/[^/\s\"']+")
SNOWFLAKE_HOST_RE = re.compile(r"\b[A-Za-z0-9_-]+(?:\.[a-z0-9-]+)*\.snowflakecomputing\.com\b")
SNOWFLAKE_ACCOUNT_RE = re.compile(r"\b[A-Z0-9]{7}-[A-Z0-9_]{3,}\b")  # organisation-account identifier
SNOWFLAKE_LOCATOR_RE = re.compile(r"(?i)(locator|account_name|account)[\w\s-]{0,12}?[\"']?\s*[:=]\s*[\"']?([A-Z]{2}\d{5})\b")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+\.)+[A-Za-z]{2,}")
SAFE_EMAIL_DOMAINS = ("example.com", "example.org", "example.net")


def _email(match):
    addr = match.group(0)
    domain = addr.rsplit("@", 1)[1].lower()
    return addr if domain.split(".")[0] == "example" or domain in SAFE_EMAIL_DOMAINS else "<email>"


class Masker:
    def __init__(self, values=None):
        self._values = {}
        for value, placeholder in (values or {}).items():
            self.add(value, placeholder)

    def add(self, value, placeholder):
        """Register an exact value to replace, e.g. the Langfuse project id or the account id."""
        value = str(value or "").strip()
        if len(value) >= 4:
            self._values[value] = placeholder

    def mask(self, text):
        if not text:
            return text
        text = str(text)
        for value in sorted(self._values, key=len, reverse=True):
            text = text.replace(value, self._values[value])
        text = ARN_ACCOUNT_RE.sub(r"\1<account>\3", text)
        text = ACCOUNT_KV_RE.sub(r"\1<account>", text)
        text = SNOWFLAKE_HOST_RE.sub("<snowflake-host>", text)
        text = SNOWFLAKE_ACCOUNT_RE.sub("<snowflake-account>", text)
        text = SNOWFLAKE_LOCATOR_RE.sub(r"\1=<snowflake-locator>", text)
        text = ACCESS_KEY_RE.sub("<aws-key>", text)
        text = LANGFUSE_KEY_RE.sub("<langfuse-key>", text)
        text = LANGFUSE_PROJECT_RE.sub(r"\1<project>", text)
        text = USER_PATH_RE.sub("/Users/<user>", text)
        return EMAIL_RE.sub(_email, text)

    def mask_obj(self, obj):
        """Mask every string inside dicts, lists and tuples; keys too."""
        if isinstance(obj, str):
            return self.mask(obj)
        if isinstance(obj, dict):
            return {self.mask_obj(k): self.mask_obj(v) for k, v in obj.items()}
        if isinstance(obj, list | tuple):
            return [self.mask_obj(v) for v in obj]
        return obj

    def leaks(self, text):
        """What would still identify the account or a credential in text that was supposed to be masked."""
        text = str(text or "")
        found = [v for v in self._values if v in text]
        found += [m.group(2) for m in ARN_ACCOUNT_RE.finditer(text)]
        found += [m.group(2) for m in ACCOUNT_KV_RE.finditer(text)]
        found += SNOWFLAKE_HOST_RE.findall(text)
        found += [m.group(0) for m in SNOWFLAKE_ACCOUNT_RE.finditer(text)]
        found += [m.group(2) for m in SNOWFLAKE_LOCATOR_RE.finditer(text)]
        found += ACCESS_KEY_RE.findall(text)
        found += LANGFUSE_KEY_RE.findall(text)
        found += [m.group(0) for m in LANGFUSE_PROJECT_RE.finditer(text) if not m.group(0).endswith("<project>")]
        found += [m.group(0) for m in USER_PATH_RE.finditer(text) if m.group(0) != "/Users/<user>"]
        found += [m.group(0) for m in EMAIL_RE.finditer(text) if _email(m) == "<email>"]
        return found
