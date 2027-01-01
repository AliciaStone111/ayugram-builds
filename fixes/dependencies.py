"""Versioned Windows dependency cache. Only publish after native preparation."""
import hashlib
import json
import ntpath
import os
from pathlib import Path, PurePosixPath
import posixpath
import shutil
import stat
import sys
import tarfile
import tempfile

ROOTS = ("Libraries", "ThirdParty")
LIMIT = 6 * 1024**3


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024**2), b""):
            h.update(chunk)
    return h.hexdigest()


def checked(name):
    parts = PurePosixPath(name).parts
    if (not parts or parts[0] not in ROOTS or "\\" in name
            or any(p == ".." or ":" in p or p.endswith((" ", "."))
                   or ntpath.isabs(p) or p.lower() == ".git" for p in parts)):
        raise ValueError(f"unsafe dependency path {name!r}")
    return Path(*parts)


def pack(root, cache, key):
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / "dependencies.tar.gz"
    with tarfile.open(archive, "w:gz", compresslevel=1, dereference=True) as tar:
        for name in ROOTS:
            base = root / name
            if not base.is_dir() or base.resolve() != base:
                raise ValueError(f"missing or redirected {name}")
            def fail(error):
                raise error
            for folder, dirs, files in os.walk(base, onerror=fail):
                def regular(entry):
                    attrs = getattr((Path(folder) / entry).lstat(), "st_file_attributes", 0)
                    return (entry.lower() != ".git" and not (attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT)
                            and not (Path(folder) / entry).is_symlink())
                dirs[:] = [d for d in dirs if regular(d)]
                for path in [Path(folder)] + [Path(folder) / f for f in files
                        if Path(f).suffix.lower() not in (".obj", ".pch", ".ilk") and regular(f)]:
                    rel = path.relative_to(root).as_posix()
                    checked(rel)
                    if path.is_file() or path.is_dir():
                        tar.add(path, arcname=rel, recursive=False)
    if archive.stat().st_size > LIMIT:
        raise ValueError("archive exceeds 6 GiB")
    manifest = dict(format=2, key=key, root=str(root), sha256=digest(archive))
    (cache / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def restore(root, cache, key, legacy):
    archive = cache / "dependencies.tar.gz"
    meta = json.loads((cache / "manifest.json").read_text(encoding="utf-8"))
    version = meta.get("format") if isinstance(meta, dict) else None
    if version not in (1, 2) or archive.stat().st_size > LIMIT:
        raise ValueError("unsupported format or oversized archive")
    if meta != dict(format=version, key=legacy if version == 1 else key,
                    root=str(root), sha256=digest(archive)):
        raise ValueError("fingerprint, build directory or SHA-256 mismatch")
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        aliases = []
        total = 0
        with tarfile.open(archive, "r:gz") as tar:
            for m in tar:
                dest = stage / checked(m.name)
                dest.parent.mkdir(parents=True, exist_ok=True)
                if m.isdir():
                    dest.mkdir(exist_ok=True)
                elif m.isfile():
                    total += m.size
                    if total > 32 * 1024**3:
                        raise ValueError("expanded cache exceeds 32 GiB")
                    with tar.extractfile(m) as src, dest.open("xb") as out:
                        shutil.copyfileobj(src, out)
                    os.utime(dest, (m.mtime, m.mtime))
                elif version == 1 and (m.issym() or m.islnk()):
                    link = m.linkname.replace("\\", "/")
                    if ntpath.splitdrive(link)[0] or link.startswith("/"):
                        raise ValueError(f"absolute dependency link at {m.name!r}")
                    parent = posixpath.dirname(m.name) if m.issym() else ""
                    aliases.append((dest, stage / checked(posixpath.normpath(posixpath.join(parent, link)))))
                else:
                    raise ValueError(f"unsupported archive entry {m.name!r}")
        for dest, target in aliases:
            if dest.exists() or not target.is_file():
                raise ValueError(f"unresolved file alias {dest.name!r}")
            shutil.copy2(target, dest)
        if any(not (stage / n).is_dir() or (root / n).exists() for n in ROOTS):
            raise ValueError("missing dependency directory or occupied destination")
        moved = []
        try:
            for n in ROOTS:
                (stage / n).rename(root / n)
                moved.append(n)
        except OSError:
            for n in moved:
                shutil.rmtree(root / n)
            raise
    print(f"Verified dependency cache v{version}. Native prepare will recheck stage keys.")
    return version


if __name__ == "__main__":
    mode, root, cache, key, legacy = sys.argv[1:]
    root, cache = Path(root), Path(cache)
    if mode == "restore":
        try:
            if restore(root, cache, key, legacy) != 2:
                sys.exit(0)  # migrate verified legacy files after preparation
        except (OSError, ValueError, tarfile.TarError, EOFError, OverflowError) as error:
            print(f"Preparing dependencies normally ({type(error).__name__}: {error!r}).")
            sys.exit(0)
        flag = "verified"
    else:
        pack(root, cache, key)
        flag = "ready"
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(flag + "=true\n")
