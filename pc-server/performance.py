"""Locally configurable performance; cached verification is not a security boundary."""
from pathlib import Path
import hashlib
import json
import os
import tempfile

PROFILES = {"quality": (2.6, 0.15), "fast": (2.0, 0.15), "ultra": (1.5, 0.15)}


def fingerprint(path, stat):
    return [str(path.resolve()), stat.st_dev, stat.st_ino, stat.st_size,
            stat.st_mtime_ns, stat.st_ctime_ns, getattr(stat, "st_birthtime_ns", None)]


def verify_model(path: Path, expected: str, cache: Path, force=False):
    """Return True on a cache hit; never cache a mismatch or unstable file."""
    path = path.resolve(strict=True)
    path_identity = fingerprint(path, path.stat())
    with path.open("rb") as model:
        # Windows stat() and fstat() can report different ctime semantics.
        # Compare each with itself, and confirm the file ID agrees.
        handle_identity = fingerprint(path, os.fstat(model.fileno()))
        if path_identity[1:5] != handle_identity[1:5]:
            raise ValueError(f"{path.name}: file changed before verification.")
        identity = [path_identity, handle_identity]
        if not force:
            try:
                if json.loads(cache.read_text(encoding="utf-8")) == {
                    "version": 1, "identity": identity, "sha256": expected
                } and fingerprint(path, path.stat()) == path_identity:
                    return True
            except (OSError, ValueError):
                pass
        digest = hashlib.file_digest(model, "sha256").hexdigest()
        after = fingerprint(path, os.fstat(model.fileno()))
    if after != handle_identity or fingerprint(path, path.stat()) != path_identity:
        raise ValueError(f"{path.name}: file changed during verification; try again.")
    if digest != expected:
        # Invalidate a previously successful entry even if metadata was restored.
        try:
            cache.unlink(missing_ok=True)
        except OSError:
            pass
        raise ValueError(f"{path.name}: SHA-256 mismatch; restore the original model.")
    temporary = None
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=cache.parent,
                                         delete=False) as output:
            temporary = Path(output.name)
            json.dump({"version": 1, "identity": identity, "sha256": expected}, output)
        os.replace(temporary, cache)
    except OSError:
        # Failure to save the cache does not make the verified model invalid.
        pass
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
    return False

def read_preferences(runtime):
    try:
        values = json.loads((runtime / "performance.json").read_text(encoding="utf-8"))
        return {"backend": values.get("backend") if values.get("backend") in ("cpu", "gpu") else "cpu",
                "profile": values.get("profile") if values.get("profile") in PROFILES else "quality"}
    except (OSError, ValueError, AttributeError):
        return {"backend": "cpu", "profile": "quality"}


def save_preferences(runtime, backend, profile):
    try:
        (runtime / "performance.json").write_text(
            json.dumps({"backend": backend, "profile": profile}), encoding="utf-8")
    except OSError:
        pass
