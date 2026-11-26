# SPDX-License-Identifier: MPL-2.0
import unittest,tempfile
from pathlib import Path
from unittest.mock import MagicMock,patch
from core import Store,Mail
from protocol import mail
import imap_folders as f

class FolderTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/'state.json')
        self.store.d['email']='me@example.org'
        self.author=Store(Path(self.tmp.name)/'author.json')
        self.author.d['email']='friend@example.org'
        self.e=self.author.make('follow',{},'me@example.org')
        self.raw=mail(self.e,'me@example.org').as_bytes()
        self.row=f.Item('INBOX',b'12',b'57',self.raw)
    def server(self,exists=True,move=True,version=b'57'):
        s=MagicMock()
        s.select.return_value=('OK',[])
        if not exists:s.select.side_effect=[('NO',[]),('OK',[]),('OK',[])]
        s.create.return_value=('OK',[])
        s.capability.return_value=('OK',[b'IMAP4rev1 UIDPLUS MOVE' if move else b'IMAP4rev1 UIDPLUS'])
        s.response.return_value=('UIDVALIDITY',[version])
        s.uid.return_value=('OK',[])
        return s
    def test_only_accepted_exact_events(self):
        bad=f.Item('INBOX',b'13',b'57',b'From: stranger@example.org\r\nSocialmail-Version: 1\r\n\r\nordinary mail')
        archive=f.Item('Socialmail',b'14',b'58',self.raw)
        missing=f.Item('INBOX',b'15',None,self.raw)
        self.assertEqual(f.candidates(self.store,[self.row,bad,archive,missing]),[])
        self.assertTrue(self.store.receive(self.e))
        self.assertEqual(f.candidates(self.store,[self.row,bad,archive,missing]),[self.row])
        self.store.d['events'][self.e['id']]={**self.e,'payload':{'changed':True}}
        self.assertEqual(f.candidates(self.store,[self.row]),[])
    def test_create_and_move_only_uid(self):
        s=self.server(exists=False)
        self.assertEqual(f.sort(s,[self.row]),(1,''))
        s.create.assert_called_once_with('Socialmail')
        s.uid.assert_called_once_with('MOVE',b'12','Socialmail')
        s.expunge.assert_not_called()
        s.close.assert_not_called()
    def test_no_move_support_no_mutation(self):
        s=self.server(move=False)
        n,note=f.sort(s,[self.row])
        self.assertEqual(n,0);self.assertIn('MOVE',note)
        s.uid.assert_not_called()
        s.select.assert_called_once_with('Socialmail',readonly=True)
    def test_uidvalidity_changed_no_move(self):
        s=self.server(version=b'58')
        self.assertEqual(f.sort(s,[self.row])[0],0);s.uid.assert_not_called()
    def test_no_folder_no_move(self):
        s=self.server();s.select.return_value=('NO',[]);s.create.return_value=('NO',[])
        self.assertEqual(f.sort(s,[self.row])[0],0);s.uid.assert_not_called()
    def test_create_empty(self):
        s=self.server(exists=False)
        self.assertEqual(f.sort(s,[])[0],0)
        s.create.assert_called_once_with('Socialmail');s.uid.assert_not_called()
    def test_reads_two_folders_readonly(self):
        s=self.server()
        def uid(cmd,*args):
            if cmd=='search':return 'OK',[b'12']
            if args[-1]=='(RFC822.SIZE)':return 'OK',[b'1 (UID 12 RFC822.SIZE 100)']
            if args[-1]=='(BODY.PEEK[])':return 'OK',[(b'1 (UID 12 BODY[]',self.raw)]
            raise AssertionError(cmd)
        s.uid.side_effect=uid
        rows=f.read(s)
        self.assertEqual([x.folder for x in rows],['Socialmail','INBOX'])
        self.assertEqual([x.raw for x in rows],[self.raw,self.raw])
        self.assertEqual([c.kwargs for c in s.select.call_args_list],[{'readonly':True},{'readonly':True}])
        s.create.assert_not_called();s.expunge.assert_not_called()
    def test_missing_folder_inbox_still_read(self):
        s=self.server();s.select.side_effect=[('NO',[]),('OK',[])]
        s.uid.return_value=('OK',[b''])
        self.assertEqual(f.read(s),[]);s.create.assert_not_called()
    def test_failed_move_no_fallback(self):
        s=self.server();s.uid.return_value=('NO',[])
        self.assertEqual(f.sort(s,[self.row])[0],0)
        s.uid.assert_called_once_with('MOVE',b'12','Socialmail');s.expunge.assert_not_called()

if __name__=='__main__':unittest.main()
