# SPDX-License-Identifier: MPL-2.0
import unittest,tempfile
from pathlib import Path
from core import Store
from protocol import event,new_key,mail,parse,public
import identity_backup as b
import address_identity as i
import friend_groups as g
from lifecycle import deleted

class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        self.a=Store(self.path/'a.json');self.b=Store(self.path/'b.json')
        self.a.d['email']='a@example.org';self.b.d['email']='b@example.org'
        for author,reader in ((self.a,self.b),(self.b,self.a)):
            e=reader.make('follow',{},author.d['email']);author.receive(e);author.pin(e)
            author.d['followers'][reader.d['email']]='active';reader.d['following'][author.d['email']]='pending'
            self.assertTrue(reader.receive(author.make('accept',{},reader.d['email'])))
        self.p=self.a.make('post',{'text':'hello','media':[]});self.a.record(self.p);self.b.receive(self.p)
        self.a.d['audiences']={self.p['id']:[self.b.d['email']]}
        g.set_members(self.b.d,'Работа',['a@example.org'])
    def test_backup(self):
        self.a.d['config']={'smtp':'secret-test'};self.a.d['remember_mail']=True
        for archive in (False,True):
            p=self.path/('archive' if archive else 'identity')
            b.export_file(self.a.d,p,'long test passphrase',archive)
            raw=p.read_bytes()
            self.assertNotIn(self.a.d['secret'].encode(),raw);self.assertNotIn(b'hello',raw)
            recovered=b.import_file(p,'long test passphrase')
            self.assertEqual(b.fingerprint(recovered),b.fingerprint(self.a.d))
            self.assertEqual(recovered['following'],self.a.d['following'])
            self.assertNotIn('config',recovered);self.assertFalse(recovered['remember_mail'])
            self.assertEqual(bool(recovered['events']),archive)
            if archive:self.assertEqual(recovered['audiences'],self.a.d['audiences'])
            with self.assertRaises(ValueError):b.import_file(p,'wrong password')
            p.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
            with self.assertRaises(ValueError):b.import_file(p,'long test passphrase')
    def test_move(self):
        new='new@example.org';old=self.a.d['email'];e=i.prepare(self.a.d,new)
        self.assertEqual(parse(mail(e,self.b.d['email']).as_bytes()),e)
        i.local_move(self.a.d,e)
        self.assertEqual(i.current(self.a.d,old),new);self.assertTrue(i.own(self.a.d,self.p))
        self.assertEqual(self.a.d['migration_outbox'][0]['remaining'],[self.b.d['email']])
        self.assertTrue(self.b.receive(e));self.assertFalse(self.b.receive(e))
        self.assertIn(new,self.b.d['following']);self.assertNotIn(old,self.b.d['following'])
        self.assertEqual(g.members(self.b.d,'Работа'),{new});self.assertEqual(g.visible_posts(self.b.d,'Работа'),[self.p])
        q=self.b.make('comment',{'post':self.p['id'],'text':'reply','parent':None},new)
        self.assertTrue(self.a.receive(q))
        d=self.a.make('delete_post',{'post':self.p['id']})
        self.assertTrue(self.b.receive(d));self.assertTrue(deleted(self.b.d,self.p))
    def test_forgery_and_replay(self):
        old=self.a.d['email'];e=event(new_key(),'forged@example.org','address_move',{'previous':old})
        self.assertFalse(self.b.receive(e))
        valid=i.prepare(self.a.d,'new@example.org')
        self.assertTrue(self.b.receive(valid))
        forged=self.a.make('address_move',{'previous':'new@example.org'})
        self.assertFalse(self.b.receive(forged))
        i.local_move(self.a.d,valid)
        with self.assertRaises(ValueError):i.prepare(self.a.d,'next@example.org')
    def test_collision(self):
        with self.assertRaises(ValueError):i.prepare(self.a.d,self.b.d['email'])
    def test_move_reader(self):
        old=self.b.d['email'];new='newb@example.org';e=i.prepare(self.b.d,new);i.local_move(self.b.d,e)
        self.assertTrue(self.a.receive(e));self.assertEqual(self.a.d['audiences'][self.p['id']],[new])
        self.assertNotIn(old,self.a.d['followers'])
    def test_relay_wrong_target(self):
        q=self.b.make('comment',{'post':self.p['id'],'text':'reply','parent':None},'unrelated@example.org')
        e=self.a.make('relay',{'event':q})
        self.assertFalse(self.b.receive(e))
if __name__=='__main__':unittest.main()
