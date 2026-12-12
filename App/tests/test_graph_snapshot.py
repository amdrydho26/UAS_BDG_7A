import gzip
import json
import unittest
from collections import Counter
from unittest.mock import Mock

from graph_snapshot import DEFAULT_SNAPSHOT, import_graph, validate_snapshot


class GraphSnapshotTest(unittest.TestCase):
    def test_bundled_snapshot_has_curriculum_slots_and_embeddings(self):
        with gzip.open(DEFAULT_SNAPSHOT, 'rt', encoding='utf-8') as source:
            snapshot = json.load(source)
        validate_snapshot(snapshot)
        self.assertEqual(len(snapshot['nodes']), 1628)
        self.assertEqual(len(snapshot['relationships']), 2637)
        nodes = {row['id']: row for row in snapshot['nodes']}
        counts = Counter(label for row in nodes.values() for label in row['labels'])
        self.assertEqual(counts['Matakuliah'], 63)
        self.assertEqual(counts['Jadwal'], 256)
        self.assertEqual(counts['SlotPilihan'], 3)
        chunks = [row['props']['embedding'] for row in nodes.values() if 'ChunkRPS' in row['labels']]
        self.assertEqual(len(chunks), 666)
        self.assertTrue(all(len(embedding) == 384 for embedding in chunks))
        codes = set()
        for rel in snapshot['relationships']:
            if rel['type'] == 'MENAWARKAN_OPSI' and nodes[rel['start']]['props']['semester'] == 7:
                course = nodes[rel['end']]['props']
                if course['bidang_pilihan'] == 'Artificial Intelligence':
                    codes.add(course['kode_kurikulum'])
        self.assertEqual(codes, {'STI2547268', 'STI2547264', 'STI2547267'})

    def test_invalid_relationship_reference_refused(self):
        snapshot = {'version': 1, 'nodes': [{'id': 0, 'labels': ['Matakuliah'], 'props': {}}],
                    'relationships': [{'start': 0, 'end': 1, 'type': 'BAGIAN_DARI', 'props': {}}]}
        with self.assertRaisesRegex(ValueError, 'relasi'):
            validate_snapshot(snapshot)

    def test_import_refuses_nonempty_target_before_writing(self):
        tx = Mock()
        tx.run.return_value.single.return_value = {'1': 1}
        with self.assertRaisesRegex(ValueError, 'tidak kosong'):
            import_graph(tx, {})
        tx.run.assert_called_once_with('MATCH (n) RETURN 1 LIMIT 1')