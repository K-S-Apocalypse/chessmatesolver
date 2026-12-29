"""Quick sample integrity and negative checks. Full enumeration runs separately."""
import csv
import tempfile
import unittest
from collections import Counter
from importlib.util import find_spec
from pathlib import Path

if find_spec("chess"):
    import chess
    from benchmarks import mate_three as campaign


@unittest.skipUnless(find_spec("chess"), "optional python-chess dependency")
class TestMateThreeCampaign(unittest.TestCase):
    def test_sample_size_sources_and_special_moves(self):
        cases = campaign.read_cases(campaign.SAMPLE)
        self.assertEqual(Counter(row[0] for row in cases), {
            "complex": 400, "castle": 150, "ep": 150, "queen": 150,
            "rook": 50, "bishop": 50, "knight": 50,
        })
        sources = {pid: chess.Board(fen) for fen, _, pid in campaign.sources()}
        castles = set()
        for group, fen, uci, source in cases:
            board = chess.Board(fen)
            self.assertTrue(board.is_valid(), fen)
            move = board.parse_uci(uci)
            if group == "complex":
                original = sources[source]
                if original.turn != board.turn:
                    original = original.mirror()
                self.assertNotEqual(board.board_fen(), original.board_fen())
                self.assertGreaterEqual(board.occupied.bit_count(), 12)
                self.assertGreaterEqual(board.legal_moves.count(), 20)
            elif group == "castle":
                self.assertTrue(board.is_castling(move))
                castles.add(uci)
            elif group == "ep":
                self.assertTrue(board.is_en_passant(move))
            else:
                self.assertEqual(chess.piece_name(move.promotion), group)
        self.assertEqual(castles, {"e1g1", "e1c1", "e8g8", "e8c8"})

    def test_reject_reflected_duplicate_even_with_new_counters(self):
        row = campaign.read_cases(campaign.SAMPLE)[0]
        other = chess.Board(row[1]).mirror()
        other.fullmove_number += 2
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.csv"
            with path.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.writer(stream)
                writer.writerows([campaign.FIELDS, row, (row[0], other.fen(), campaign.mirror_uci(row[2]), row[3])])
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                campaign.read_cases(path)

    def test_one_move_castling_mate_is_not_a_three_move_case(self):
        board = chess.Board("8/8/8/6B1/1Q6/3k2N1/8/R3K3 w Q - 0 1")
        with self.assertRaisesRegex(AssertionError, "shorter"):
            campaign.check_witness(board, "castle", board.parse_uci("e1c1"))

    def test_reference_restrictions_also_apply_to_defender(self):
        fen = "6k1/6B1/8/6N1/8/1K6/2pp4/7R w - - 0 1"
        self.assertEqual(campaign.check_presets(fen), (3, 2, 2))

    def test_generated_case_round_trip(self):
        case = campaign.generate_case((20261230, 0))
        self.assertEqual(case, campaign.generate_case((20261230, 0)))
        count, _ = campaign.check_case(case)
        self.assertGreaterEqual(count, 1)
        campaign.check_options(case)
