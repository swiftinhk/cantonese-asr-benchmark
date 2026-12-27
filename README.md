# Cantonese & Code-Switching AI ASR Benchmark (Hong Kong Meetings)

[繁體中文版 README](./README.zh-Hant.md) · [Full Interactive Report (EN)](https://workprompt.app/en/benchmarks/cantonese-asr/) · [完整繁中實測報告](https://workprompt.app/benchmarks/cantonese-asr/)

Open evaluation methodology, diagnostic scoring toolkit, and verified aggregate engineering results from **113+ logged runs across 10 SHA-256-locked audio fixtures** measuring real-world Hong Kong Cantonese + English code-switching speech recognition in [WorkPrompt](https://workprompt.app/en/).

> **First-Party Benchmark Disclosure**
> All metrics published here are first-party internal engineering benchmarks measuring WorkPrompt's own production pipeline (legacy v12, standard batch, and current v13) across 10 SHA-256-locked recordings over 113+ runs. They are not third-party certifications or claims against competitors on unshared audio. To protect speaker privacy, zero raw private audio, private dialogue, personal names, or private project names are published in this repository.

---

## Why Single-Number WER Hides Cantonese Meeting Failures

In Hong Kong and APAC workplaces, speakers switch naturally between colloquial Cantonese (`口語`) and English business terminology (`API`, `deck`, `pipeline`, `Q1`, `KPI`) inside the same sentence. A single aggregate WER masks four failure modes that break meeting transcripts:

1. **Dropped English code-switches** — business terms, product names, and acronyms transcribed as nonsense CJK homophones.
2. **Colloquial Simplified `系 → 係` orthography leaks** — Cantonese copula `係` drifting into Simplified `系` while legitimate Traditional compounds (`系統`, `關係`, `聯繫`) must remain `系`.
3. **Clipped sentence heads** — over-aggressive VAD slicing off soft Cantonese sentence-initial syllables (inverting meaning).
4. **Speaker ID explosion & clause swallowing** — short ASR session rotations inflating speaker counts and asymmetric bigram deduplication swallowing 50-character turns.

---

## Verified Aggregate Results (Baseline v12 / Standard Batch vs. Production v13)

Machine-readable summary: [`data/benchmark_summary.json`](./data/benchmark_summary.json)

| Scenario | Acoustic Profile | Baseline (v12 / Batch) | Production v13 | Net Gain & Hygiene |
|---|---|---|---|---|
| **Scenario A — Close-Mic Voice Clip** | Single speaker, Cantonese + EN; mirrors native macOS `ScreenCaptureKit` digital capture | Standard Batch: **90.5% GT**, **50.0% EN recall** | **95.0%–96.8% GT**, **94.0% EN recall** | **+4.5 to +6.3 pp GT**, **+44 pp EN**, `0.0%` `系→係` leak, `0` head losses, `0` loops, `0.0s` fast-skip |
| **Scenario B — Multi-Speaker Conference Room** | 300s near + far speakers (93.7% active speech), 86 EN code-switches, fast turns | Baseline v12: **62.9% GT**, **71.0% EN recall**, **30.9% `系` leak** *(Batch only: 52.7% GT)* | **82.0% GT**, **85%–92% EN recall**, **0.0% `系` leak** | **+19.1 pp GT**, **-30.9 pp leak**, `0` head losses, `0` loops, `~8.9s` targeted verify (5 spans) |
| **Scenario C — Tough Far-Field 5–7 Speaker Room** | 300s quiet boardroom (`raw median RMS ~0.0026`) with reverberation | Standard Batch: **34.9% GT**, **54.0% EN recall** *(v13 live only: 54.3%–56.2% GT)* | **66.5%–67.5% GT**, **85.0% EN recall** *(Live + two-pass -20 LUFS leveled verify)* | **+31.6 to +32.6 pp GT**, **+31 pp EN**, **+10.3 pp over live alone**, `0.0%` leak, `~8.9s` verify (8 spans) |

---

## 6 Cantonese & Code-Switching ASR Anti-Patterns (Do-Not-Repeat Registry)

Machine-readable registry: [`data/anti_patterns.json`](./data/anti_patterns.json)

| # | Area | Anti-Pattern (Observed Regression) | Production v13 Fix |
|---|---|---|---|
| **01** | Session Lifecycle | Short session rotation (`~116s`) resets `speaker_0/1` ~44 times in an 86-min call, inflating counts up to **160 speakers**. | Extend live sessions to `900s` with `90s` heartbeat leases; never wipe committed turns on reconnect. |
| **02** | Language Routing | Unconstrained 99-language `multilang_mode=true` hallucinates **Vietnamese** on Cantonese contour-tone pauses and particles. | Pin `language_code=yue` + secondary `en` and disable unconstrained 99-language auto-detect on Cantonese streams. |
| **03** | VAD Tuning | Tightening VAD silence `< 0.95s` slices off soft Cantonese sentence heads and triggers formal Mandarin vocabulary drift. | Lock calibrated VAD (`vad_silence_threshold_secs=1.15s`, `min_speech_duration_ms=200ms`, `vad_threshold=0.55`) -> `0` head losses. |
| **04** | Keyterm Injection | Stuffing mixed Latin/CJK keyterm lists into Cantonese batch ASR triggers full-paragraph **Yale Romanization explosions**, token loops, and `+20%` API surcharge. | Remove ASR-layer keyterm stuffing (`0` loops); move domain terminology to post-ASR LLM polish grounded in pre-meeting PDF/PPT decks. |
| **05** | Real-Time AGC | Aggressive live AGC (`maxGain >= 7.0`) distorts English fricatives, cutting **English recall by 12.6–16.3 pp** and raising far-field dropped clauses (`4 -> 11`). | Keep conservative live AGC (`speechGateMultiplier=2.2`, `maxNoiseFloor=0.012`, `0` hard clips); recover quiet far-field spans post-recording via two-pass `-20 LUFS` leveling + targeted audio verify. |
| **06** | Deduplication | Asymmetric bigram overlap (`inter / min(len(a), len(b))`) lets a 1-char commit score `~0.8` against a 50-char clause, silently swallowing full sentences. | Use **symmetric bigram overlap** requiring `>= 6` chars on both sides + strict temporal overlap guard (`start < prev.end`). |

---

## Open Diagnostic Scorer (`eval/score_cantonese_asr.py`)

This repository includes a zero-dependency Python 3 scorer implementing the 5 Cantonese + English code-switching diagnostic metrics plus the symmetric bigram deduplication reference function.

```bash
# Run the unit tests
python3 -m unittest discover -s eval -v

# Score a JSON fixture of {reference, hypothesis} utterances
python3 eval/score_cantonese_asr.py eval/sample_fixtures.json
```

Example JSON output:

```json
{
  "utterances": 3,
  "ground_truth_accuracy_pct": 100.0,
  "english_code_switch_recall_pct": 100.0,
  "english_terms_matched": 8,
  "english_terms_total": 8,
  "simplified_xi_leak_pct": 0.0,
  "leaked_xi_count": 0,
  "total_copula_sites": 2,
  "sentence_head_losses": 0,
  "short_fragments_count": 0,
  "short_fragments_pct": 0.0,
  "repetition_loops": 0
}
```

---

## Related Engineering Guides

- **Full Interactive Benchmark Report**: [2027 Cantonese & Code-Switching AI ASR Benchmark (WorkPrompt)](https://workprompt.app/en/benchmarks/cantonese-asr/)
- **Cantonese Spoken-to-Formal Minutes Workflow**: [How to Turn Colloquial Cantonese Meetings into Formal Written Minutes](https://workprompt.app/en/guides/cantonese-spoken-to-formal-minutes/)
- **macOS Native Capture (No BlackHole / No Bots)**: [How to Record Zoom & Teams System Audio on Mac Without BlackHole](https://workprompt.app/en/guides/record-zoom-teams-mac-without-blackhole/)
- **Try WorkPrompt (Mac, iPhone, iPad & Web — 60 mins free)**: [workprompt.app](https://workprompt.app/en/)

## License

MIT License — see [`LICENSE`](./LICENSE).
