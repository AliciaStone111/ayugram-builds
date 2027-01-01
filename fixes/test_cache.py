"""Small cache round trip, independent of the installed SDK and Ninja version."""
import runpy, os, shutil, tempfile, sys
from pathlib import Path
m=runpy.run_path(sys.argv[1])
env=m['pack'].__globals__
env['identity']=lambda root,key,deadline: {'key': key}
env['compile_commands']=lambda out:{}
with tempfile.TemporaryDirectory() as d:
    root=Path(d).resolve()
    for name in m['ROOT_NAMES']: (root/name).mkdir()
    out=root/'tdesktop/out'
    out.mkdir()
    for name in ('CMakeCache.txt','.ninja_log','example.obj'):
        (out/name).write_bytes(b'original')
    source=root/'tdesktop/source.cpp'
    source.write_text('v1')
    link=root/'Libraries/header-link'
    try:
        link.symlink_to(source)
        (out/'output-link').symlink_to(source)
        (root/'Libraries/dangling').symlink_to(root/'Libraries/missing')
    except OSError:
        if os.name!='nt': raise
    if hasattr(os,'mkfifo'): os.mkfifo(root/'Libraries/pipe')
    cache=root/'cache'
    assert m['pack'](root,cache,'x')['ready']
    shutil.rmtree(out)
    source.write_text('v2')
    state=m['prepare'](root,cache,'x')
    assert state['changed_inputs']==1 and state['restored_objects']==1
    assert (out/'example.obj').read_bytes()==b'original' and not (out/'output-link').exists()
    assert source.read_text()=='v2'
    shutil.rmtree(out)
    if link.is_symlink():
        link.unlink()
        assert not m['optional']('prepare',root,cache,'x')['restored']
    (cache/'main-build.tar.gz').write_bytes(b'corrupt')
    assert not m['optional']('prepare',root,cache,'x')['restored'] and not out.exists()
print('PASS: pack, dirty source, link handling, invalid archive fallback')
