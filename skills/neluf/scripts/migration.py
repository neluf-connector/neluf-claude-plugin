"""Local workspace state. Only explicitly named public files enter the archive."""
from difflib import SequenceMatcher
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".avif"}
MAX_BYTES = 25 * 1024 * 1024


def digest(data):
    return sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()


def safe_path(root, name):
    parsed = urlsplit(name)
    relative = Path(unquote(parsed.path))
    if (parsed.scheme or parsed.netloc or parsed.query or parsed.fragment or not relative.parts
            or relative.anchor or ".." in relative.parts or ":" in str(relative)):
        raise ValueError("Expected a relative local file")
    root = root.resolve()
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink() or (current.exists() and
                getattr(current.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("Links are not accepted")
    if not current.resolve().is_relative_to(root.resolve()):
        raise ValueError("Path escapes workspace")
    return current


def local_file(root, name):
    path = safe_path(root, name)
    if not path.is_file():
        raise ValueError("Missing local file")
    return path


def allowed(name):
    return bool(re.fullmatch(r"[A-Za-z0-9_-]+\.html|style\.css|preview\.js|"
                             r"(?:design|components|migration)\.json|"
                             r"assets/[A-Za-z0-9_-]+\.(?:png|jpe?g|webp|avif|woff2)", name))


def merge(base, ours, theirs):
    """Three-way merge, conservative wherever edits overlap or files disappear."""
    if ours == base or ours == theirs:
        return theirs, False
    if theirs == base:
        return ours, False
    if None in (base, ours, theirs):
        return ours, True
    original = base.splitlines(True)
    edits = []
    for content in (ours, theirs):
        lines = content.splitlines(True)
        for op, a, b, i, j in SequenceMatcher(None, original, lines).get_opcodes():
            if op != "equal":
                edits.append((a, b, lines[i:j]))
    result, cursor, last = [], 0, None
    for edit in sorted(edits):
        if edit == last:
            continue
        a, b, lines = edit
        if a < cursor or last and last[0] == a:
            return ours, True
        result.extend(original[cursor:a])
        result.extend(lines)
        cursor, last = b, edit
    return b"".join(result + original[cursor:]), False


def save(root, files, migration, resume):
    state = safe_path(root, ".rebuild/state.json")
    previous = json.loads(state.read_bytes()) if resume else {}
    changes, conflicts = {}, []
    files["migration.json"] = b""
    for name in sorted(set(previous) | set(files), key=lambda n: (n == "migration.json", n)):
        if not allowed(name):
            raise ValueError("Invalid project state")
        dest = safe_path(root, name)
        baseline = safe_path(root, ".rebuild/base/" + name)
        base = baseline.read_bytes() if name in previous else None
        if base is not None and digest(base) != previous[name]:
            raise ValueError("Damaged merge baseline")
        ours = dest.read_bytes() if dest.exists() else None
        if name == "migration.json":
            # An identical resume should keep the last migration evidence and approval valid.
            if (base and not conflicts and all(v == "unchanged" for v in changes.values())
                    and not json.loads(base).get("conflicts")
                    and json.loads(base).get("generated") == migration["generated"]):
                files[name] = base
            else:
                files[name] = encode(dict(migration, changes=changes, conflicts=conflicts))
        theirs = files.get(name)
        if name.startswith("assets/") and ours != base and ours != theirs and theirs != base:
            value, conflict = ours, True
        else:
            value, conflict = merge(base, ours, theirs)
        if conflict:
            conflicts.append(name)
            candidate = safe_path(root, ".rebuild/conflicts/" + name)
            candidate.parent.mkdir(exist_ok=True, parents=True)
            if theirs is not None:
                candidate.write_bytes(theirs)
            elif candidate.exists():
                candidate.unlink()
            # Keep the original ancestor until resolution. Re-running cannot silently clear it.
            if base is None:
                files.pop(name, None)
            else:
                files[name] = base
            continue
        if name != "migration.json":
            changes[name] = ("preserved" if value == ours and ours != theirs else
                             "merged" if value != theirs else "unchanged" if ours == theirs else
                             "added" if ours is None else "removed" if value is None else "updated")
        if value != ours:
            if value is None:
                dest.unlink()
            else:
                dest.parent.mkdir(exist_ok=True, parents=True)
                dest.write_bytes(value)
        if theirs is not None and theirs != base:
            baseline.parent.mkdir(exist_ok=True, parents=True)
            baseline.write_bytes(theirs)
        if theirs is None and baseline.exists():
            baseline.unlink()
    state.parent.mkdir(exist_ok=True, parents=True)
    state.write_bytes(encode({k: digest(v) for k, v in files.items()}))
    safe_path(root, ".rebuild/conflicts.json").write_bytes(encode(conflicts))
    if conflicts:
        raise ValueError("Kept local edits. Resolve .rebuild/conflicts.json before approval")


def public_files(root):
    conflict = safe_path(root, ".rebuild/conflicts.json")
    if conflict.exists() and json.loads(conflict.read_bytes()):
        raise ValueError("Resolve conflicts first")
    design = json.loads(local_file(root, "design.json").read_bytes())
    names = {"style.css", "design.json", "components.json", "migration.json", "index.html"}
    for page in design["pages"]:
        if not re.fullmatch(r"[A-Za-z0-9_-]+\.html", page["file"]):
            raise ValueError("Invalid page file")
        names.add(page["file"])
    if safe_path(root, "preview.js").exists():
        names.add("preview.js")
    for path in safe_path(root, "assets").iterdir():
        if allowed("assets/" + path.name):
            names.add("assets/" + path.name)
    return {name: local_file(root, name) for name in sorted(names)}


def approval(files):
    checks = {name: digest(path.read_bytes()) for name, path in files.items()}
    return {"format": "local-approval-v3", "files": checks, "sha256": digest(encode(checks))}


def approve(root, target):
    receipt = approval(public_files(root))
    with target.open("xb") as out:
        out.write(encode(receipt))
    print(receipt["sha256"])


def pack(root, archive, receipt):
    paths = public_files(root)
    expected = json.loads(receipt.read_bytes())
    if approval(paths) != expected:
        raise ValueError("Preview has changed. Review again before approval")
    with archive.open("xb") as stream:
        try:
            with ZipFile(stream, "w") as output:
                for name, path in paths.items():
                    data = path.read_bytes()
                    if digest(data) != expected["files"][name]:
                        raise ValueError("Preview changed during packaging")
                    output.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
        except BaseException:
            stream.close()
            archive.unlink()
            raise
