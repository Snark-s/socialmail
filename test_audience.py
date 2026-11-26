# SPDX-License-Identifier: MPL-2.0
import unittest
import friend_groups as g
from lifecycle import archive

class AudienceTests(unittest.TestCase):
    def setUp(self):
        self.d={'email':'me@example.org','following':{'a@example.org':'active','b@example.org':'active','pending@example.org':'pending'},'followers':{'a@example.org':'active','c@example.org':'active','inactive@example.org':'pending'},'events':{}}
        g.set_members(self.d,'Работа',['a@example.org','b@example.org','c@example.org','inactive@example.org'])
    def test_group_only_confirmed_readers(self):
        self.assertEqual(g.recipients(self.d,'group','Работа'),['a@example.org','c@example.org'])
        self.assertEqual(g.recipients(self.d,'all'),['a@example.org','c@example.org'])
        self.assertEqual(g.recipients(self.d,'private'),[])
        self.assertEqual(g.recipients(self.d,'group','Друзья'),[])
    def test_unknown_group_never_falls_back(self):
        with self.assertRaises(ValueError):g.recipients(self.d,'group','Missing')
    def test_follower_only_group(self):
        g.set_contact(self.d,'c@example.org',['Друзья'])
        self.assertEqual(g.recipients(self.d,'group','Друзья'),['c@example.org'])
    def test_history_excludes_restricted(self):
        for pid,mode in [('a','all'),('b','private'),('c','group')]:
            self.d['events'][pid]={'id':pid,'kind':'post','author':self.d['email'],'time':'2026-01-01'}
            self.d.setdefault('post_scopes',{})[pid]={'mode':mode}
        self.assertEqual([p['id'] for p in archive(self.d,'a@example.org')],['a'])
        g.remove(self.d,'Работа')
        self.assertEqual([p['id'] for p in archive(self.d,'a@example.org')],['a'])
if __name__=='__main__':unittest.main()
