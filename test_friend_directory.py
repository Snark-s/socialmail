# SPDX-License-Identifier: MPL-2.0
import tempfile,unittest
from pathlib import Path
from core import Store
from protocol import event,new_key,parse,mail
import friend_directory as f

class DirectoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.owner,self.reader,self.friend,self.other=[Store(Path(self.tmp.name)/n) for n in ('owner','reader','friend','other')]
        for s,n in zip((self.owner,self.reader,self.friend,self.other),('owner','reader','friend','other')):s.d['email']=n+'@example.org'
        for s in (self.reader,self.friend):
            a=s.d['email'];o=self.owner.d['email']
            q=s.make('follow',{},o);self.owner.receive(q);self.owner.pin(q);self.owner.d['followers'][a]='active'
            s.d['following'][o]='pending';s.receive(self.owner.make('accept',{},a))
    def test_both_consents(self):
        a=self.reader.d['email'];o=self.owner.d['email']
        self.assertEqual(f.available(self.owner.d,a),[])
        grant=self.friend.make('friend_permission',{'allow':True},o)
        self.assertTrue(self.owner.receive(parse(mail(grant,o).as_bytes())))
        req=self.reader.make('friend_list_request',{},o);self.assertTrue(self.owner.receive(req))
        self.assertEqual(f.requests(self.owner.d),[req])
        self.assertIsNone(f.snapshot(self.reader.d,o))
        self.assertEqual(f.available(self.owner.d,a),[grant])
        e=self.owner.make('friend_list',{'permissions':[grant]},a)
        self.assertTrue(self.reader.receive(parse(mail(e,a).as_bytes())))
        self.assertEqual(f.snapshot(self.reader.d,o),e)
        self.assertNotIn(self.friend.d['email'],self.reader.d['pins'])
        self.assertEqual(f.available(self.owner.d,self.other.d['email']),[])
        revoke=self.friend.make('friend_permission',{'allow':False},o)
        self.assertTrue(self.owner.receive(revoke));self.assertEqual(f.available(self.owner.d,a),[])
    def test_invalid_grants(self):
        a=self.reader.d['email'];o=self.owner.d['email']
        grant=self.friend.make('friend_permission',{'allow':True},a)
        with self.assertRaises(ValueError):self.owner.make('friend_list',{'permissions':[grant]},a)
        unknown=self.other.make('friend_permission',{'allow':True},o)
        self.assertFalse(self.owner.receive(unknown))
        self.assertFalse(self.owner.receive(self.other.make('friend_list_request',{},o)))
        with self.assertRaises(ValueError):self.owner.make('friend_list',{'permissions':[self.friend.make('friend_permission',{'allow':False},o)]},a)
    def test_wrong_recipient(self):
        e=self.owner.make('friend_list',{'permissions':[]},self.friend.d['email'])
        self.assertFalse(self.reader.receive(e))
    def test_removed_contact(self):
        a=self.reader.d['email'];o=self.owner.d['email']
        self.owner.receive(self.friend.make('friend_permission',{'allow':True},o))
        self.owner.d['followers'].pop(self.friend.d['email'])
        self.assertEqual(f.available(self.owner.d,a),[])
if __name__=='__main__':unittest.main()
