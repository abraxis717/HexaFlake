"""Regression tests for strict registry identities and bounded admission."""
from dataclasses import replace
from itertools import repeat
import unittest

from src.registry import (
    MAX_EDGES, MAX_LOOKUP, FlatRegistry, MicroRegistry,
    address_to_code, code_to_address, fixture,
)


class RegistryHardening(unittest.TestCase):
    def setUp(self):
        self.rows = fixture(64)

    def test_numeric_relation_id_aliases(self):
        for cls in (FlatRegistry, MicroRegistry):
            for bad in (False, 0.0):
                with self.subTest(registry=cls.__name__, bad=repr(bad)):
                    with self.assertRaisesRegex(ValueError, 'RELATION_IDS'):
                        cls((replace(self.rows[0], relation_id=bad), *self.rows[1:]))

    def test_digit_and_depth_aliases(self):
        for digit in ((False, 0), (0.0, 0), ([], 0)):
            with self.assertRaisesRegex(ValueError, 'ADDRESS_DIGIT_INVALID'):
                address_to_code((1, digit))
        for depth in (True, 1.0):
            with self.assertRaisesRegex(ValueError, 'DEPTH_INVALID'):
                address_to_code(code_to_address(0, 1), depth)

    def test_invalid_addresses_before_hashing(self):
        for cls in (FlatRegistry, MicroRegistry):
            for bad in ([], (4, ([], 0), (0, 0), (0, 0), (0, 0))):
                with self.assertRaises(ValueError):
                    cls((replace(self.rows[0], source=bad), *self.rows[1:]))

    def test_bounded_relation_admission(self):
        for cls in (FlatRegistry, MicroRegistry):
            def oversized():
                for _ in range(MAX_EDGES + 1):
                    yield self.rows[0]
                self.fail('registry read beyond capacity sentinel')
            with self.assertRaisesRegex(ValueError, 'BAD_REGISTRY_SIZE_OR_TYPE'):
                cls(oversized())
            self.assertEqual(cls(iter(self.rows)).relations, self.rows)

    def test_lookup_identity_and_count(self):
        source, target, channel = self.rows[0].key
        invalid = ((source, target, False), (source, target, 0.0),
                   ([], target, channel), (source, target),
                   ((4, (False, 0), *source[2:]), target, channel))
        class Misreported:
            def __len__(self):
                return 1
            def __iter__(self):
                return repeat((source, target, channel), MAX_LOOKUP + 1)
        for cls in (FlatRegistry, MicroRegistry):
            registry = cls(self.rows)
            for key in invalid:
                with self.assertRaises(ValueError):
                    registry.resolve([key])
            with self.assertRaisesRegex(ValueError, 'INVALID_LOOKUP_COUNT'):
                registry.resolve(Misreported())
            with self.assertRaises(KeyError):
                registry.resolve([(source, target, 100)])
            self.assertEqual(registry.resolve([self.rows[0].key]), [0])

    def test_invalid_subtree_prefix(self):
        flat, micro = FlatRegistry(self.rows), MicroRegistry(self.rows)
        for lookup in (flat.subtree_scan, flat.subtree_sorted, micro.subtree):
            for addr in (None, (), [], (False,), (1, (0.0, 0))):
                with self.assertRaises(ValueError):
                    lookup(addr)

    def test_identity_index_consistency(self):
        registry = MicroRegistry(self.rows)
        registry.check_consistency()
        registry.identity[(code_to_address(1), code_to_address(1), 99)] = 0
        with self.assertRaisesRegex(ValueError, 'IDENTITY_INDEX_CORRUPTED'):
            registry.check_consistency()
        registry = MicroRegistry(self.rows)
        registry.identity[self.rows[0].key] = False
        with self.assertRaisesRegex(ValueError, 'IDENTITY_INDEX_CORRUPTED'):
            registry.check_consistency()
