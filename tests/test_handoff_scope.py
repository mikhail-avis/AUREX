"""Review candidate before execution. Run with the trial directory first on sys.path."""
from types import SimpleNamespace
import unittest
from aurex.handoff_scope import effective_actions as effective

class HandoffTests(unittest.TestCase):
    def call(self,*scopes):
        a,b,c,d,e=scopes
        return effective(a,SimpleNamespace(action_ceiling=b),c,d,e)
    def test_contract(self):
        result=self.call(*[('read','read','inspect')]*5)
        self.assertIs(type(result),frozenset)
        self.assertEqual(result,{'read','inspect'})
    def test_every_boundary(self):
        for i in range(5):
            args=[('read','publish')]*5
            args[i]=('read','other')
            with self.subTest(i=i):
                self.assertEqual(self.call(*args),{'read'})
                args[i]=()
                self.assertEqual(self.call(*args),frozenset())
    def test_revocation(self):
        scope=('run',)
        profile=SimpleNamespace(action_ceiling=scope)
        self.assertEqual(effective(scope,profile,scope,scope,scope),{'run'})
        self.assertEqual(effective(scope,profile,scope,(),scope),frozenset())
        profile.action_ceiling=()
        self.assertEqual(effective(scope,profile,scope,scope,scope),frozenset())
    def test_missing(self):
        scope=('read',)
        self.assertEqual(effective(scope,object(),scope,scope,scope),frozenset())
    def test_invalid(self):
        class Text(str):pass
        class Seq(tuple):pass
        for i in range(5):
            for val in [None,'read',['read'],Seq(('read',)),('read',''),('read',Text('x')),('read',1),('read',' x'),('read','x '),('read',[])]:
                with self.subTest(i=i,val=val):
                    args=[('read',)]*5
                    args[i]=val
                    self.assertEqual(self.call(*args),frozenset())
if __name__=='__main__':unittest.main()
