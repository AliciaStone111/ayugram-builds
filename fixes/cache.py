"""Upgrade the SHA-verified Ninja cache helper before computing the cache key."""
from pathlib import Path
import sys
import hashlib

path=Path(sys.argv[1])
s=path.read_text(encoding="utf-8-sig")
def replace(old,new):
    global s
    if s.count(old)!=1: raise ValueError(f"Unknown cache helper: {old}")
    s=s.replace(old,new)
replace('FORMAT = 2','FORMAT = 3')
replace('def files_below(folder, deadline, inputs=False):', '''def special(path):
    import stat
    mode = path.lstat()
    return path.is_symlink() or bool(getattr(mode, "st_file_attributes", 0)
                                    & stat.FILE_ATTRIBUTE_REPARSE_POINT)

def note_link(path, root, links):
    # Never archive or touch a link. An in-tree target is hashed separately
    # as a regular input. Include the link mapping in the restore contract.
    relative = path.relative_to(root).as_posix()
    safe_relative(relative, ROOT_NAMES)
    target = path.resolve(strict=False)
    if not any(target.is_relative_to(root / name) for name in ROOT_NAMES):
        raise CacheUnavailable('external input link: ' + relative)
    if target.is_relative_to(root / "tdesktop/out"):
        raise CacheUnavailable('input links into build output: ' + relative)
    links[relative] = [target.relative_to(root).as_posix(), target.exists()]

def files_below(folder, deadline, inputs=False, links=None):
    if special(folder):
        raise CacheUnavailable('unexpected linked cache root: ' + folder.name)''')
replace("""            if child.is_symlink():
                raise CacheUnavailable('input or output directory contains a symbolic link')""","""            if special(child):
                if inputs:
                    note_link(child, folder.parent, links)
                continue""")
replace("""            if path.is_symlink() or not path.is_file():
                raise CacheUnavailable('input or output is not a regular file')""","""            if special(path):
                if inputs:
                    note_link(path, folder.parent, links)
                continue
            if not path.is_file():
                print('Cache: ignoring non-file', path.relative_to(folder), flush=True)
                continue""")
replace('def snapshot_inputs(root, deadline):','def snapshot_inputs(root, deadline, links):')
replace('files_below(folder, deadline, inputs=True)','files_below(folder, deadline, inputs=True, links=links)')
replace('current = snapshot_inputs(root, deadline)',"""links = {}
    current = snapshot_inputs(root, deadline, links)
    if links != data.get('links'):
        raise CacheUnavailable('input links changed')""")
replace('inputs = snapshot_inputs(root, deadline)',"""links = {}
    inputs = snapshot_inputs(root, deadline, links)""")
replace("'identity': context, 'inputs': inputs,", "'identity': context, 'inputs': inputs, 'links': links,")
replace('stat = (root / name).stat()', '''if special(root / name):
                raise CacheUnavailable('input replaced by link during verification')
            stat = (root / name).stat()''')
replace('info = output.gettarinfo(str(path), arcname=',"""if special(path) or not path.is_file():
                        raise CacheUnavailable('output changed during packing')
                    info = output.gettarinfo(str(path), arcname=""")
replace('compresslevel=1) as output:', 'compresslevel=1, dereference=True) as output:')
# Do not leave an optional cache failure invisible in a successful build.
replace("if mode == 'pack' and result.get('ready') and os.environ.get('GITHUB_OUTPUT'):", """if mode == 'pack' and not result.get('ready'):
        print('::warning::Application cache not saved: ' + str(result.get('reason')))
    if mode == 'pack' and result.get('ready') and os.environ.get('GITHUB_OUTPUT'):""")
compile(s,str(path),'exec')
path.write_bytes(s.encode())
print("Ninja cache helper", hashlib.sha256(s.encode()).hexdigest())
