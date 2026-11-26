# SPDX-License-Identifier: MPL-2.0
import unittest,tempfile
from pathlib import Path
from core import Store
import friend_groups as g

class GroupsTests(unittest.TestCase):
    def setUp(self):
        self.d={'email':'me@example.org','following':{'a@example.org':'active','b@example.org':'active','c@example.org':'pending'},'followers':{'a@example.org':'active'},'events':{}}
        for i,a in enumerate(('me@example.org','a@example.org','b@example.org','c@example.org','other@example.org')):
            self.d['events'][str(i)]={'kind':'post','author':a}
    def test_defaults(self):
        self.assertEqual(list(g.groups(self.d)),['Друзья','Работа'])
        self.assertEqual(len(g.visible_posts(self.d)),3)
    def test_multiple_groups(self):
        g.set_contact(self.d,'a@example.org',['Друзья','Работа'])
        for n in ('Друзья','Работа'):
            self.assertEqual(g.members(self.d,n),{'a@example.org'})
            self.assertEqual([p['author'] for p in g.visible_posts(self.d,n)],['a@example.org'])
    def test_pending_and_unrelated(self):
        g.set_members(self.d,'Работа',['a@example.org','c@example.org','other@example.org'])
        self.assertEqual(g.members(self.d,'Работа'),{'a@example.org','c@example.org'})
        self.assertEqual([p['author'] for p in g.visible_posts(self.d,'Работа')],['a@example.org'])
    def test_edit_does_not_change_social_graph(self):
        original=self.d['following'].copy(),self.d['followers'].copy(),self.d['events'].copy()
        n=g.add(self.d,'  Мои   коллеги  ');g.set_members(self.d,n,['b@example.org']);n=g.rename(self.d,n,'Коллеги')
        self.assertEqual(g.members(self.d,n),{'b@example.org'})
        g.remove(self.d,n)
        self.assertEqual(original,(self.d['following'],self.d['followers'],self.d['events']))
    def test_names(self):
        for n in ('','все','друзья','x'*41):
            with self.assertRaises(ValueError):g.add(self.d,n)
    def test_forget(self):
        g.set_contact(self.d,'a@example.org',['Друзья','Работа']);g.forget_contact(self.d,'a@example.org')
        self.assertFalse(g.members(self.d,'Работа'));self.assertFalse(g.members(self.d,'Друзья'))
    def test_persist(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'state.json';s=Store(p);s.d['following']=self.d['following'].copy()
            g.set_contact(s.d,'a@example.org',['Работа']);s.save()
            self.assertEqual(g.members(Store(p).d,'Работа'),{'a@example.org'})
if __name__=='__main__':unittest.main()
