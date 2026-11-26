# SPDX-License-Identifier: MPL-2.0
import unittest,tempfile
from pathlib import Path
from core import Store
from protocol import event,new_key,mail,parse
from lifecycle import deleted,archive,history_requests,may_relay

class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.a,self.b,self.c=[Store(Path(self.tmp.name)/n) for n in 'abc']
        for s,n in zip((self.a,self.b,self.c),'abc'):s.d['email']=n+'@example.org'
        for s in (self.b,self.c):
            req=s.make('follow',{},self.a.d['email']);self.a.receive(req);self.a.pin(req);self.a.d['followers'][s.d['email']]='active'
            s.d['following'][self.a.d['email']]='pending';s.receive(self.a.make('accept',{},s.d['email']))
        self.p=self.a.make('post',{'text':'old','media':[]});self.a.record(self.p)
        self.a.d['audiences']={self.p['id']:[self.b.d['email']]}
        self.assertTrue(self.b.receive(self.p))
    def test_delete_post(self):
        e=self.a.make('delete_post',{'post':self.p['id']})
        self.assertEqual(parse(mail(e,self.b.d['email']).as_bytes()),e)
        self.assertTrue(self.b.receive(e));self.assertTrue(deleted(self.b.d,self.p))
        self.assertFalse(self.b.receive(self.p));self.assertTrue(deleted(self.b.d,self.p))
        self.a.record(e);self.assertEqual(archive(self.a.d,self.c.d['email']),[])
    def test_delete_before_post(self):
        e=self.a.make('delete_post',{'post':self.p['id']})
        self.assertTrue(self.c.receive(e));self.assertTrue(self.c.receive(self.p));self.assertTrue(deleted(self.c.d,self.p))
    def test_forged_delete(self):
        e=event(new_key(),self.a.d['email'],'delete_post',{'post':self.p['id']})
        with self.assertRaises(ValueError):self.b.receive(e)
        self.assertFalse(deleted(self.b.d,self.p))
        other=self.c.make('delete_post',{'post':self.p['id']})
        self.b.pin(other);self.assertFalse(self.b.receive(other))
    def test_comment_delete(self):
        self.a.d['audiences'][self.p['id']].append(self.c.d['email']);self.c.receive(self.p)
        q=self.b.make('comment',{'text':'hello','post':self.p['id'],'parent':None},self.a.d['email'])
        self.b.record(q);self.assertTrue(self.a.receive(q));self.assertTrue(self.c.receive(self.a.make('relay',{'event':q})))
        evil=self.c.make('delete_comment',{'post':self.p['id'],'comment':q['id']},self.a.d['email'])
        self.assertFalse(self.a.receive(evil))
        d=self.b.make('delete_comment',{'post':self.p['id'],'comment':q['id']},self.a.d['email'])
        self.b.record(d);self.assertTrue(self.a.receive(d))
        r=self.a.make('relay',{'event':d});self.assertEqual(parse(mail(r,self.c.d['email']).as_bytes()),r)
        self.assertTrue(self.c.receive(r));self.assertTrue(deleted(self.c.d,q));self.assertTrue(deleted(self.a.d,q));self.assertTrue(deleted(self.b.d,q))
    def test_history(self):
        reader=self.c.d['email'];req=self.c.make('history_request',{},self.a.d['email'])
        self.assertEqual(parse(mail(req,self.a.d['email']).as_bytes()),req)
        self.assertTrue(self.a.receive(req));self.assertEqual(history_requests(self.a.d),[req])
        self.assertEqual(archive(self.a.d,reader),[self.p])
        self.assertEqual(archive(self.a.d,self.b.d['email']),[])
        self.assertTrue(self.c.receive(parse(mail(self.p,reader).as_bytes())))
        self.a.d['audiences'][self.p['id']].append(reader)
        self.assertEqual(archive(self.a.d,reader),[])
        self.a.d['followers'].pop(reader);self.assertFalse(history_requests(self.a.d))
    def test_old_discussion_not_shared(self):
        reader=self.c.d['email'];self.a.d['history_grants']={self.p['id']:{reader:'2026-11-26T15:00:00+00:00'}}
        old={'time':'2026-11-26T14:59:59+00:00','payload':{'post':self.p['id']}}
        new={'time':'2026-11-26T15:00:01+00:00','payload':{'post':self.p['id']}}
        self.assertFalse(may_relay(self.a.d,old,reader));self.assertTrue(may_relay(self.a.d,new,reader))
if __name__=='__main__':unittest.main()
