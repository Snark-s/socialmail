# SPDX-License-Identifier: MPL-2.0
import unittest
import friend_groups as g
from lifecycle import archive

class GroupHistoryTests(unittest.TestCase):
    def setUp(self):
        self.d={'email':'me@example.org','following':{},'followers':{},'events':{},'post_scopes':{},'audiences':{}}
        self.reader='new@example.org'
        for i,mode,group in [('one','group','Друзья'),('two','group','Работа'),('private','private',None),('all','all',None)]:
            self.d['events'][i]={'id':i,'author':self.d['email'],'kind':'post','time':'2026-01-01','key':'test'}
            self.d['post_scopes'][i]={'mode':mode,'group':group}
            self.d['audiences'][i]=[]
    def ids(self,group=None):return [p['id'] for p in archive(self.d,self.reader,group)]
    def test_empty_group(self):
        self.assertEqual(g.recipients(self.d,'group','Друзья'),[])
        self.assertEqual([p['id'] for p in g.visible_posts(self.d,'Друзья')],['one'])
    def test_explicit_history(self):
        self.d['followers'][self.reader]='active'
        self.assertEqual(self.ids('Друзья'),[])
        g.set_contact(self.d,self.reader,['Друзья'])
        self.assertEqual(self.ids('Друзья'),['one'])
        self.assertEqual(self.ids(),['all'])
        self.assertEqual(self.ids('Работа'),[])
        self.d['audiences']['one']=[self.reader]
        self.assertEqual(self.ids('Друзья'),[])
    def test_revocation_and_rename_delete(self):
        self.d['followers'][self.reader]='active'
        g.set_contact(self.d,self.reader,['Друзья'])
        g.rename(self.d,'Друзья','Близкие')
        self.assertEqual(self.ids('Близкие'),['one'])
        g.set_contact(self.d,self.reader,[])
        self.assertEqual(self.ids('Близкие'),[])
        g.remove(self.d,'Близкие');g.add(self.d,'Близкие')
        g.set_contact(self.d,self.reader,['Близкие'])
        self.assertEqual(self.ids('Близкие'),[])
        self.assertIn('one',[p['id'] for p in g.visible_posts(self.d)])
    def test_pending(self):
        self.d['followers'][self.reader]='pending'
        g.set_contact(self.d,self.reader,['Друзья'])
        self.assertEqual(self.ids('Друзья'),[])
if __name__=='__main__':unittest.main()
