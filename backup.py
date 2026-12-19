#!/usr/bin/env python3
"""Consistent local SQLite snapshots, never modifies the active database."""
import os, sqlite3, time, pathlib, tempfile, contextlib
def backup(root, retention=14):
    os.umask(0o077)
    root=pathlib.Path(root); out=root/'backups'; out.mkdir(mode=0o700,exist_ok=True)
    stamp=time.strftime('%Y%m%d-%H%M%S'); target=out/(stamp+'.sqlite3')
    fd,tmp=tempfile.mkstemp(prefix='.snapshot-',dir=out); os.close(fd)
    try:
        with contextlib.closing(sqlite3.connect((root/'state.sqlite3').as_uri()+'?mode=ro',uri=True,timeout=20)) as src, contextlib.closing(sqlite3.connect(tmp)) as dst:
            src.backup(dst)
            dst.execute("PRAGMA journal_mode=DELETE")
            dst.commit()
            if dst.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise RuntimeError('snapshot integrity check failed')
        with contextlib.closing(sqlite3.connect(pathlib.Path(tmp).as_uri()+"?mode=ro",uri=True)) as check:
            if check.execute("PRAGMA integrity_check").fetchone()[0]!="ok": raise RuntimeError("closed snapshot check failed")
        os.replace(tmp,target)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    snapshots=sorted(out.glob('????????-??????.sqlite3'),reverse=True)
    for old in snapshots[retention:]: old.unlink()
    print('Snapshot verified:',target.name)
    return target
if __name__=='__main__': backup(pathlib.Path(__file__).resolve().parent)
