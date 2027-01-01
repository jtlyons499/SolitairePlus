from tests.support import locate
import ast
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
import pygame
from solitaireplus.app.cosmetic_assets import CosmeticCatalog, SingleDriftCache
from solitaireplus.games.poker import five_o_ui as five

class CustomizationFinishTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  pygame.init();pygame.display.set_mode((1366,768))
 @classmethod
 def tearDownClass(cls):pygame.quit()
 def test_missing_and_invalid_pngs_use_default_but_cannot_be_equipped(self):
  with tempfile.TemporaryDirectory() as directory:
   p=Path(directory);default=p/'default.png';bad=p/'bad.png';missing=p/'missing.png'
   image=pygame.Surface((8,8));image.fill((30,40,50));pygame.image.save(image,default);bad.write_bytes(b'broken PNG')
   catalog=CosmeticCatalog({'default':{'path':str(default)},'missing':{'path':str(missing)},'bad':{'path':str(bad)}},'default')
   self.assertFalse(catalog.available('missing'));self.assertFalse(catalog.available('bad'))
   self.assertIs(catalog.surfaces['missing'],catalog.surfaces['default'])
   self.assertIs(catalog.surfaces['bad'],catalog.surfaces['default'])
   image.fill((80,90,100));pygame.image.save(image,missing);pygame.image.save(image,bad)
   catalog.refresh(force=True)
   self.assertTrue(catalog.available('missing'));self.assertTrue(catalog.available('bad'))
   self.assertEqual(catalog.surfaces['missing'].get_at((0,0))[:3],(80,90,100))
 def test_surface_dictionary_identity_survives_later_art_installation(self):
  with tempfile.TemporaryDirectory() as directory:
   p=Path(directory);default=p/'default.png';later=p/'later.png';pygame.image.save(pygame.Surface((8,8)),default)
   catalog=CosmeticCatalog({'default':{'path':str(default)},'later':{'path':str(later)}},'default');bound=catalog.surfaces
   pygame.image.save(pygame.Surface((12,12)),later);catalog.refresh(force=True)
   self.assertIs(bound,catalog.surfaces);self.assertEqual(bound['later'].get_size(),(12,12))
 def test_animation_cache_holds_one_background_and_rebuilds_only_when_needed(self):
  cache=SingleDriftCache();source=pygame.Surface((8,8))
  with patch('solitaireplus.app.cosmetic_assets.pygame.transform.smoothscale',wraps=pygame.transform.smoothscale) as scale:
   first=cache.get('a',source,(16,16));self.assertIs(first,cache.get('a',source,(16,16)))
   second=cache.get('b',source,(16,16));self.assertIs(second,cache.surface);self.assertIsNot(first,second)
   self.assertEqual(scale.call_count,2)
 def test_drawing_and_clicks_share_sorted_catalog_order(self):
  function=locate.function_node('draw_customize_menu')
  assignment=next(n for n in ast.walk(function) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='asset_ids' for t in n.targets))
  self.assertEqual(ast.unparse(assignment.value),'get_customize_asset_ids()')
  equip=locate.function_node('equip_customize_item')
  env=dict(get_customize_data=Mock(),cosmetic_art_available=Mock(return_value=False),
           state=SimpleNamespace(selected_felt='f_default'), table=SimpleNamespace(sync_selected_cosmetics=Mock()))
  exec(compile(ast.Module(body=[equip],type_ignores=[]),'equip integration','exec'),env)
  env['equip_customize_item']('missing');self.assertEqual(env['state'].selected_felt,'f_default')
  env['get_customize_data'].assert_called_once_with()
  env['cosmetic_art_available'].assert_called_once_with('missing')
  env['table'].sync_selected_cosmetics.assert_not_called()
 def test_five_o_controls_clear_all_columns_and_right_edge_is_aligned(self):
  for column in five.FIVE_O_PLAYER_COLUMN_RECTS:
   last=pygame.Rect(column.centerx-five.CARD_SIZE[0]//2,column.y+8+4*five.STACK_OFFSET,*five.CARD_SIZE)
   self.assertGreater(five.ACTION_Y,last.bottom+20)
   self.assertFalse(any(last.colliderect(rect) for rect in five.BET_PRESET_RECTS))
  self.assertEqual(five.FIVE_O_ACTION_RECTS[five.ACTION_BET].right,five.FIVE_O_PLAYER_COLUMN_RECTS[-1].right)
  self.assertLessEqual(five.FIVE_O_NEXT_RECT.bottom,768)
