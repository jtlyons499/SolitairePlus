"""Release content (never reuse mutable dialogue as a runtime binary)."""
import ast
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools import make_manifest as mm
from solitaireplus.app import paths

ROOT=Path(__file__).resolve().parents[2]
DIALOGUE='solitaireplus/games/poker/wild_west_dialogue'

def spec_data():
    tree=ast.parse((ROOT/'SolitairePlus.spec').read_text(encoding='utf-8'))
    selected=[]
    for node in tree.body:
        if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id in {'CONTENT_ROOTS','CONTENT_SUFFIXES','PRIVATE_PARTS'}:
            selected.append(node)
        elif isinstance(node,ast.FunctionDef) and node.name=='content_files':
            selected.append(node)
    env={'Path':Path,'project':ROOT}
    exec(compile(ast.Module(body=selected,type_ignores=[]),'SolitairePlus.spec','exec'),env)
    return env

class ReleaseContentTests(unittest.TestCase):
    def test_runtime_content_present_and_authoring_review_excluded(self):
        env=spec_data()
        included={Path(dest,Path(source).name).as_posix() for source,dest in env['content_files'](env['CONTENT_ROOTS'])}
        self.assertTrue({f'{DIALOGUE}/wild_west_dialogue.json',f'{DIALOGUE}/wild_west_interface.json','data/wild_west_dialogue_recovery.json','data/wild_west_npcs.json','assets/wild_west/sfx/rocket_shot.wav','assets/wild_west/sfx/rocket_kill.wav'}<=included)
        self.assertNotIn(f'{DIALOGUE}/wild_west_dialogue_review.json',included)
        # The private authoring file is intentionally absent in clean CI checkouts.
        # Test exclusion using a disposable representative file instead.
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/DIALOGUE; folder.mkdir(parents=True)
            for name in ("wild_west_dialogue.json", "wild_west_interface.json", "wild_west_dialogue_review.json"):
                (folder/name).write_text("{}")
            selected={Path(dest,Path(source).name).as_posix() for source,dest in env["content_files"]([(str(folder),DIALOGUE)])}
            self.assertEqual(selected,{f"{DIALOGUE}/wild_west_dialogue.json",f"{DIALOGUE}/wild_west_interface.json"})

    def test_private_and_development_files_not_packaged(self):
        env=spec_data()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ('good.png','art/source.psd','saves/profile_1.json','backups/authored.json','wild_west_progression.json','.env','credentials.json','notes.md','__pycache__/a.pyc','wild_west_dialogue_review.json'):
                item=root/name;item.parent.mkdir(parents=True,exist_ok=True);item.write_bytes(b'x')
            self.assertEqual(env['content_files']([(str(root),'assets')]),[(str(root/'good.png'),'assets')])

    def test_reuse_never_restores_old_dialogue_even_when_runtime_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            rel=f'{mm.DATA_DIR}/{DIALOGUE}/wild_west_dialogue.json'
            old=root/'previous'/rel; old.parent.mkdir(parents=True);old.write_text('old')
            new=root/'dist'/rel;new.parent.mkdir(parents=True);new.write_text('new')
            manifest=root/'previous.json'
            manifest.write_text(json.dumps({'schema':1,'files':mm.scan(root/'previous'),'components':{'runtime':{'source_hash':'same'}}}))
            with patch.object(mm,'source_hash',return_value='same'):
                mm.cmd_reuse(root/'dist',manifest,root/'previous',None)
            self.assertEqual(new.read_text(),'new')
            self.assertEqual(mm.component_of(rel),'content')

    def test_recovery_dealing_descriptions_are_the_authored_current_values(self):
        from solitaireplus.games.poker.wild_west_text_books import read_section
        current=read_section(ROOT/DIALOGUE,'dealing_descriptions.json')
        snapshot=json.loads((ROOT/'data/wild_west_dialogue_recovery.json').read_text(encoding='utf-8'))
        self.assertEqual(snapshot['dealing_descriptions.json'],current)
        self.assertTrue(all('PLACEHOLDER' not in line for line in current.values()))

    def test_bundle_paths_resolve_independently_of_working_directory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            with patch.object(paths.sys,'_MEIPASS',d,create=True):
                self.assertEqual(paths.asset('wild_west','sfx','rocket_shot.wav'),root/'assets/wild_west/sfx/rocket_shot.wav')
                self.assertEqual(paths.data('wild_west_dialogue_recovery.json'),root/'data/wild_west_dialogue_recovery.json')

if __name__=='__main__':
    unittest.main()
