"""Explicit parts belong to a declared object, never guessed from their labels."""
from copy import deepcopy
import unittest
from ds.blocking_contract import validate_blocking
from ds.workflow import WorkflowError
from tests.test_red_relationship_templates import IDS,example,built


class ObjectPartOwnershipTests(unittest.TestCase):
    def test_optional_declared_parent_is_valid_and_leaves_original_scene_untouched(self):
        source=example();source['production']['blocking']['objects']['grip']['part_of']='object:prop'
        before=deepcopy(source)
        self.assertEqual(validate_blocking(source),[])
        self.assertEqual(source,before)

    def test_invalid_parent_types_unknown_self_and_cycle_fail(self):
        for value in (True,[],{},'prop','subject:a','object:missing','object:grip'):
            with self.subTest(value=value):
                source=example();source['production']['blocking']['objects']['grip']['part_of']=value
                self.assertTrue(any(i['code'].startswith('BLOCKING_PART_') for i in validate_blocking(source)))
        source=example();objects=source['production']['blocking']['objects']
        objects['grip']['part_of']='object:base';objects['base']['part_of']='object:grip'
        self.assertTrue(any(i['code']=='BLOCKING_PART_CYCLE' for i in validate_blocking(source)))

    def test_parts_of_another_object_cannot_be_reassigned_by_template(self):
        source=example();objects=source['production']['blocking']['objects']
        objects['cup']={'kind':'prop','label':'另一只杯子'}
        objects['grip']['label']='另一只杯子的杯柄';objects['grip']['part_of']='object:cup'
        objects['base']['part_of']='object:prop'
        with self.assertRaises(WorkflowError):built(IDS[2],scene=source)

    def test_absent_parent_is_actionable_instead_of_claimed_as_verified(self):
        source=example();source['production']['blocking']['objects']['grip'].pop('part_of',None)
        with self.assertRaisesRegex(WorkflowError,'part_of'):built(IDS[2],scene=source)

    def test_production_schema_exposes_optional_part_membership(self):
        from ds.production import production_schema
        self.assertIn('part_of?', production_schema().get('blocking_objects', {}))
