"""Factory transport boundary tests; no network or model calls."""
import ast
import copy
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('factory_adapter',Path(__file__).resolve().parents[1]/'scripts'/'hermes-factory-ssh.py')
adapter=importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)

class FactoryAdapterTest(unittest.TestCase):
    def setUp(self):
        self.payload={'agentId':'api-worker-2','combo':'dashboard-high','mode':'analysis','system':'Trusted backend persona and immutable policy.','input':{'taskId':'task-1','instruction':'Review supplied contract'}}

    def test_fixed_routing_no_remote_target_or_credentials_in_payload(self):
        self.assertEqual(adapter.validate(self.payload),self.payload)
        for changes in [dict(combo='gpt-anything'),dict(agentId='../root'),dict(mode='shell'),dict(api_key='fake'),dict(base_url='https://evil.example'),dict(system='x'*20001),dict(input=[]),dict(agentId='ceo',combo='dashboard-low')]:
            payload=copy.deepcopy(self.payload)
            payload.update(changes)
            with self.subTest(changes=changes),self.assertRaises(ValueError):adapter.validate(payload)

    def test_remote_entrypoint_compiles_with_required_stdin_module_and_disables_tools(self):
        tree=ast.parse(adapter.REMOTE)
        imports={alias.name for node in ast.walk(tree) if isinstance(node,ast.Import) for alias in node.names}
        self.assertIn('sys',imports)
        constructor=next(node for node in ast.walk(tree) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='AIAgent')
        keywords={keyword.arg:keyword.value for keyword in constructor.keywords}
        self.assertEqual(ast.literal_eval(keywords['enabled_toolsets']),[])
        self.assertTrue(ast.literal_eval(keywords['skip_memory']))
        self.assertTrue(ast.literal_eval(keywords['skip_context_files']))

if __name__=='__main__':unittest.main()
