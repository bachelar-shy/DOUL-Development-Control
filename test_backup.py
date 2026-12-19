import tempfile,sqlite3,unittest
from pathlib import Path
from backup import backup
class BackupTest(unittest.TestCase):
    def test_wal_snapshot_reopens_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); db=root/'state.sqlite3'
            c=sqlite3.connect(str(db));c.execute('PRAGMA journal_mode=WAL');c.execute('create table tasks(id text)');c.execute("insert into tasks values('TEST')");c.commit()
            p=backup(root)
            with sqlite3.connect(p.as_uri()+'?mode=ro',uri=True) as d:
                self.assertEqual(d.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                self.assertEqual(d.execute('select id from tasks').fetchone()[0],'TEST')
            c.close()
if __name__=='__main__':unittest.main()
