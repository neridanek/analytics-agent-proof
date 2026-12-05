"""Nothing committed may name an employer, a client or a private tool, nor carry a personal address or number.

The protected names are kept only as (length, sha256 of the lower-case name), so this file does not contain them.
Every tracked file (plus new files not ignored by git, so a commit is guarded before it is made) is cut into
alphanumeric runs (a hyphen, underscore or dot joins runs: `a-b-c` is also checked as `abc`); every substring of a
run that has the length of a protected name is hashed and compared.
"""

import hashlib
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

HASHES = {  # (length of the name, sha256 of the name in lower case)
    (6, "a93e16733cd4466eae9fcd83fb99cc8e7a5985f48506dc35ae6144b95a5cebb1"),
    (9, "a707f89bd944e2641156c1db918c400ad40fbe496edac88d85b96bd797cf6baf"),
    (9, "3ce00840c22a30f32b5709a03d94c5bdff82fb1caf704a6d2009ac064cbb8bee"),
    (5, "5274c43996b7972d0cc6fb49d305849b750593a3c67086a7eb8b14e5abd6d156"),
    (6, "8f3db343bd519dbde3e0fdfac2fba0e4b7b2a5023fdaf9aa481325a9f3546153"),
    (17, "98fa9a5fa7e7ae0ff2b1a66e690c2a1cdfb9cc368822210603b0da1fbbb35e60"),
    (6, "88301243b6b8009edece33ae91268d19b64d775ee222dc4bb8820d8cb2f718ce"),
    (7, "0c075f7a00ff04fb70e54a9335588e3837665a7960930a64d04583a47603c7e1"),
    (7, "6f9692e4a389d4637d04c7e4f7c83d588d6e3e76eb6c42e2cd0ac30ca0cf8e62"),
    (14, "bed4427d204b42c06cbf4b3f96f904dda8923a922e7df696cf4c069861630d98"),
    (17, "d078c34685346296712bef789ac16659bdad87de8bcf8bb340a5e16373390b89"),
    (18, "2adeefce3a81cdd58e2b67576a08b2e6ef99d840fb86790528ce48853d85bfc9"),
}
PERSONAL_RE = re.compile("@" + "gmail" + "|" + r"\+" + "48", re.IGNORECASE)
RUN_RE = re.compile(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*")
# PNG bytes are compressed: text in an image is not searchable this way, and random bytes give false hits.
SKIP_SUFFIXES = {".png"}


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def protected(text, hashes=HASHES):
    """True when `text` contains a protected name (case-insensitive, also inside a longer word)."""
    want = {}
    for n, h in hashes:
        want.setdefault(n, set()).add(h)
    for run in set(RUN_RE.findall(text.lower())):
        compact = re.sub(r"[-_.]", "", run)
        for n, digests in want.items():
            for i in range(len(compact) - n + 1):
                if sha(compact[i : i + n]) in digests:
                    return True
    return False


def files():
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    return [ROOT / p for p in out.split("\0") if p and (ROOT / p).is_file()]


def hits():
    found = []
    for path in files():
        if path.suffix.lower() in SKIP_SUFFIXES:
            continue
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            continue
        rel = path.relative_to(ROOT)
        for n, line in enumerate(text.splitlines(), 1):
            if PERSONAL_RE.search(line) or protected(line):
                found.append(f"{rel}:{n}")
    return found


def test_scan_sees_files():
    assert any(p.name == "Makefile" for p in files())


def test_zero_traces():
    assert hits() == []


def test_detector_catches_a_planted_name():
    word = "plantedname"
    hashes = HASHES | {(len(word), sha(word))}
    for s in [word, word.upper(), f"see {word.title()} team", f"{word}code", f"x/{word}/y", "a-" + word + "-b"]:
        assert protected(s, hashes), s
    assert not protected("nothing to see here", hashes)
    assert not protected(word)  # the planted word is not in the real list


def test_detector_joins_hyphenated_names():
    joined = "setup" + "kit" + "x"
    hashes = {(len(joined), sha(joined))}
    assert protected("my-setup-kit-x", hashes) and protected("my_setupkitx", hashes)


def test_png_is_skipped_but_its_dot_source_is_scanned():
    assert ".png" in SKIP_SUFFIXES
    assert ".dot" not in SKIP_SUFFIXES and ".svg" not in SKIP_SUFFIXES


def test_personal_patterns():
    for s in ["x@" + "gmail.com", "+" + "48 600"]:
        assert PERSONAL_RE.search(s), s


def test_every_hash_is_reachable():
    """Each stored length must be the length of the hashed name, or that name is never checked.

    The names are not in the repo, so this check runs where they are known: set AAP_PROTECTED_NAMES to the
    comma-separated names (a private shell, not CI). Without it, only the shape of the table is checked.
    """
    assert all(isinstance(n, int) and n > 0 and len(h) == 64 for n, h in HASHES)
    names = [x.strip() for x in os.environ.get("AAP_PROTECTED_NAMES", "").split(",") if x.strip()]
    for name in names:
        compact = re.sub(r"[-_.]", "", name.lower())
        assert (len(compact), sha(compact)) in HASHES, f"name #{names.index(name)} not stored with its length"
        assert protected(f"x {name.upper()} y"), f"name #{names.index(name)} not detected"
