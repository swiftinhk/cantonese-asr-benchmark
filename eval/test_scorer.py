import unittest

from score_cantonese_asr import (
    detect_repetition_loops,
    detect_sentence_head_loss,
    english_code_switch_recall,
    evaluate_pairs,
    mixed_accuracy,
    should_deduplicate_turns,
    simplified_xi_leak_stats,
    symmetric_bigram_overlap,
)


class TestCantoneseASRScorer(unittest.TestCase):
    def test_mixed_accuracy_perfect_and_partial(self):
        ref = "我哋聽日 review 個 API spec"
        self.assertAlmostEqual(mixed_accuracy(ref, ref), 1.0)
        self.assertLess(mixed_accuracy(ref, "我哋聽日 review 個 spec"), 1.0)

    def test_english_code_switch_recall(self):
        ref = "呢個 sprint 要搞掂 Docker 同 Kubernetes deployment"
        hyp = "呢個 sprint 要搞掂 Docker 同 deployment"
        rec, matched, total = english_code_switch_recall(ref, hyp)
        self.assertEqual((matched, total), (3, 4))
        self.assertAlmostEqual(rec, 0.75)

    def test_simplified_xi_leak_ignores_valid_compounds(self):
        clean = "呢個系統同客戶關係管理係最關鍵嘅部分"
        rate, leaked, total = simplified_xi_leak_stats(clean)
        self.assertEqual((leaked, total), (0, 1))
        self.assertAlmostEqual(rate, 0.0)

        dirty = "呢個系統其實系唔系要重寫？"
        rate2, leaked2, total2 = simplified_xi_leak_stats(dirty)
        self.assertEqual((leaked2, total2), (2, 2))
        self.assertAlmostEqual(rate2, 1.0)

    def test_sentence_head_loss_detection(self):
        ref = "其實我哋上個月已經傾過呢個方案"
        clipped = "我哋上個月已經傾過呢個方案"
        intact = "其實我哋上個月已經傾過呢個方案"
        self.assertTrue(detect_sentence_head_loss(ref, clipped))
        self.assertFalse(detect_sentence_head_loss(ref, intact))

    def test_repetition_loop_detection(self):
        normal = "今次會議主要確認下季預算同人力安排"
        looped = "我哋需要確認我哋需要確認我哋需要確認我哋需要確認"
        self.assertEqual(detect_repetition_loops(normal), 0)
        self.assertGreaterEqual(detect_repetition_loops(looped), 1)

    def test_symmetric_bigram_dedup_prevents_clause_swallowing(self):
        short_commit = "係"
        long_clause = "係我哋下個月要同香港同新加坡團隊一齊對齊嘅正式產品發佈時間表同埋風險清單"
        self.assertEqual(symmetric_bigram_overlap(short_commit, long_clause), 0.0)
        self.assertFalse(should_deduplicate_turns(short_commit, 10.0, long_clause, 9.5))

        dup_a = "我哋今日主要檢視 Q1 客戶留存率同埋新功能進度"
        dup_b = "我哋今日主要檢視 Q1 客戶留存率同埋新功能進度。"
        self.assertGreater(symmetric_bigram_overlap(dup_a, dup_b), 0.9)
        self.assertTrue(should_deduplicate_turns(dup_a, 10.0, dup_b, 9.5))
        self.assertFalse(should_deduplicate_turns(dup_a, 10.0, dup_b, 10.5))

    def test_evaluate_pairs_aggregate(self):
        report = evaluate_pairs(
            [
                ("呢個系統唔係好難，API 已經 ready。", "呢個系統唔系好難，API 已經 ready。"),
            ]
        )
        self.assertEqual(report.utterances, 1)
        self.assertEqual(report.english_terms_matched, 2)
        self.assertEqual(report.leaked_xi_count, 1)
        self.assertEqual(report.simplified_xi_leak_pct, 100.0)


if __name__ == "__main__":
    unittest.main()
