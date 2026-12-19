import json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import manager as m
class Tests(unittest.TestCase):
    def setUp(self):
        self.sync=patch.object(m,'sync_worker_states'); self.sync.start(); self.budget=patch.object(m,'resource_budget',return_value={'available_slots':20}); self.budget.start(); self.tmp=tempfile.TemporaryDirectory(); self.old=m.DB; m.DB=Path(self.tmp.name)/'state.sqlite'; m.setup()
    def tearDown(self): m.DB=self.old; self.tmp.cleanup(); self.sync.stop(); self.budget.stop()
    def task(self,id='T',deps='[]',sha=None):
        with m.sql() as c:
            c.execute('INSERT INTO tasks(id,title,prompt,roles,deps,priority,max_attempts,updated,ci_sha) VALUES(?,?,?,?,?,?,?,?,?)',(id,'test','read only','["codex1"]',deps,1,2,time.time(),sha))
    def state(self,id='T'):
        with m.sql() as c: return dict(c.execute('SELECT * FROM tasks WHERE id=?',(id,)).fetchone())
    def test_quota(self):
        self.assertEqual(m.parse_quota('codex1','Model: GPT-6-Luna (reasoning high)\n5h limit: 90% left\nWeekly limit: 71% left')[:2],(90,71))
        self.assertEqual(m.parse_quota('neon','Weekly Limit Remaining\n[ ] 2.46%\nFive Hour Limit Remaining\n[ ] 100.00%')[:2],(100,2.46))
        with self.assertRaises(ValueError): m.parse_quota('codex1','5h limit: 90% left')
    def test_marker(self):
        self.assertEqual(m.result_line('ORCH_RESULT aabb SUCCESS','aabb'),'SUCCESS')
        self.assertIsNone(m.result_line('instructions ORCH_RESULT aabb SUCCESS','aabb'))
    def test_pause(self):
        self.task()
        with patch.object(m,'refresh') as f: m.tick(); f.assert_not_called()
        self.assertEqual(self.state()['state'],'queued')
    def test_dispatch_dependency(self):
        self.task('A'); self.task('B','["A"]')
        with m.sql() as c: m.setting(c,'paused','0')
        with patch.object(m,'refresh',return_value=['codex1']),patch.object(m,'live',return_value={'status':{'state':'idle'},'turn':3}),patch.object(m,'js',return_value={'started':True}) as send:
            m.tick(); send.assert_called_once()
        self.assertEqual(self.state('A')['state'],'running'); self.assertEqual(self.state('B')['state'],'queued')
    def test_unknown_dispatch_blocked(self):
        self.task()
        with m.sql() as c: m.setstate(c,'T','dispatching',worker='codex1',turn=3,nonce='abc')
        with patch.object(m,'live',return_value={'status':{'state':'idle'},'turn':3}):
            with m.sql() as c: m.reconcile(c)
        self.assertEqual(self.state()['state'],'blocked')
    def test_confirmed_turn_and_marker(self):
        self.task()
        with m.sql() as c: m.setstate(c,'T','running',worker='codex1',turn=3,nonce='abc')
        with patch.object(m,'live',return_value={'status':{'state':'done'},'turn':4}),patch.object(m,'hc',return_value='ORCH_RESULT abc SUCCESS'):
            with m.sql() as c: m.reconcile(c)
        self.assertEqual(self.state()['state'],'success')
    def test_missing_marker(self):
        self.task()
        with m.sql() as c: m.setstate(c,'T','running',worker='codex1',turn=3,nonce='abc')
        with patch.object(m,'live',return_value={'status':{'state':'done'},'turn':4}),patch.object(m,'hc',return_value='done'):
            with m.sql() as c: m.reconcile(c)
        self.assertEqual(self.state()['state'],'blocked')
    def test_failed_retry(self):
        self.task()
        with m.sql() as c: m.setstate(c,'T','running',worker='codex1',turn=3,nonce='abc',attempt=1)
        with patch.object(m,'live',return_value={'status':{'state':'done'},'turn':4}),patch.object(m,'hc',return_value='ORCH_RESULT abc FAILED'):
            with m.sql() as c: m.reconcile(c)
        self.assertEqual(self.state()['state'],'queued')
    def test_ci_exact_sha(self):
        sha='a'*40; self.task(sha=sha)
        with m.sql() as c: m.setstate(c,'T','ci')
        fake=[{'headSha':'b'*40,'status':'completed','conclusion':'success','databaseId':7}]
        with patch.object(m,'call',return_value=json.dumps(fake)):
            with m.sql() as c: m.reconcile(c)
        self.assertEqual(self.state()['state'],'ci')
        fake[0]['headSha']=sha
        with patch.object(m,'call',return_value=json.dumps(fake)):
            with m.sql() as c: m.reconcile(c)
        self.assertEqual(self.state()['state'],'success')
    def test_resource_capacity_not_fixed(self):
        gib=1024**3
        self.assertGreaterEqual(m.resource_slots(10,1.6,16*gib,48,{}),3)
        self.assertGreaterEqual(m.resource_slots(20,1,64*gib,80,{}),10)
        self.assertEqual(m.resource_slots(10,9,16*gib,70,{}),0)
        self.assertEqual(m.resource_slots(10,1,16*gib,20,{}),0)
        with self.assertRaises(ValueError): m.resource_slots(10,1,16*gib,120,{})
    def test_all_eligible_workers_dispatch_without_fixed_cap(self):
        members={f'worker{i}':{'cwd':f'/fixture/worker{i}','terminal':f't{i}'} for i in range(5)}
        with m.sql() as c:
            m.setting(c,'paused','0')
            for i,role in enumerate(members):
                c.execute('INSERT INTO tasks(id,title,prompt,roles,deps,priority,max_attempts,updated) VALUES(?,?,?,?,?,?,?,?)',(str(i),'test','scope',json.dumps([role]),'[]',1,1,time.time()))
        with patch.object(m,'MEMBERS',members),patch.object(m,'refresh',return_value=list(members)),patch.object(m,'live',return_value={'status':{'state':'idle'},'turn':3}),patch.object(m,'js',return_value={'started':True}) as send:
            m.tick(); self.assertEqual(send.call_count,5)
        self.assertTrue(all(self.state(str(i))['state']=='running' for i in range(5)))
    def test_pressure_blocks_new_work_not_running(self):
        self.task('A'); self.task('B')
        with m.sql() as c:
            m.setting(c,'paused','0'); m.setstate(c,'A','running',worker='codex1',turn=3,nonce='abc')
        with patch.object(m,'resource_budget',return_value={'available_slots':0}),patch.object(m,'live',return_value={'status':{'state':'working'},'turn':3}),patch.object(m,'refresh') as refresh:
            m.tick(); refresh.assert_not_called()
        self.assertEqual(self.state('A')['state'],'running'); self.assertEqual(self.state('B')['state'],'queued')
    def test_workspace_overlap_guard(self):
        members={'a':{'cwd':'/fixture/a'},'b':{'cwd':'/fixture/a/child'},'c':{'cwd':'/fixture/c'}}
        with patch.object(m,'MEMBERS',members):
            self.assertTrue(m.workspace_overlaps('b',{'a'})); self.assertFalse(m.workspace_overlaps('c',{'a'}))
if __name__=='__main__': unittest.main()
