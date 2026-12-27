# 香港廣東話與中英夾雜 AI 語音轉錄（ASR）實測基準與評分工具

[English README](./README.md) · [完整繁中實測報告](https://workprompt.app/benchmarks/cantonese-asr/) · [Full Interactive Report (EN)](https://workprompt.app/en/benchmarks/cantonese-asr/)

本儲存庫公開 [WorkPrompt](https://workprompt.app/) 團隊針對**香港廣東話口語＋中英夾雜會議語音轉錄（ASR）**的評估方法論、**113+ 次回歸實驗（10 組 SHA-256 鎖定真實錄音）**彙總數據、**6 個已驗證並永久列入黑名單的工程避坑教訓**，以及可直接執行的零依賴 Python 診斷評分工具。

> **第一方基準透明聲明**
> 本儲存庫數據皆為 WorkPrompt 內部工程團隊針對自家生產管線（舊版 v12、標準 Batch 與現行 v13）所執行的第一方回歸測試結果，並非第三方機構認證或針對未共享音檔之競品橫評。為保護講者私隱，本儲存庫**不包含任何原始私人錄音、對話原文、真實姓名或專案機密**。

---

## 一、三種真實會議聲學難度實測結果

機器可讀數據：[`data/benchmark_summary.json`](./data/benchmark_summary.json)

| 測試場景 | 聲學特徵 | 基準線（v12 / 標準 Batch） | WorkPrompt 生產版 v13 | 關鍵提升與穩定性 |
|---|---|---|---|---|
| **場景 A：近場單講者粵英混語** | 模擬 Mac `ScreenCaptureKit` 數碼系統內錄 | 標準 Batch：**90.5% 準確率**、**50.0% 英文召回** | **95.0%–96.8% 準確率**、**94.0% 英文召回** | **+4.5～+6.3 pp 準確率**、**+44 pp 英文召回**、`0.0%`「系→係」漏網、`0` 吞句頭、`0` 重複迴圈 |
| **場景 B：多講者會議室（300 秒）** | 93.7% 高密度發言、近遠講者交錯、86 次中英切換 | 舊版 v12：**62.9% 準確率**、**71.0% 英文召回**、**30.9%「系」字漏網** | **82.0% 準確率**、**85%–92% 英文召回**、**0.0%「系」字漏網** | **+19.1 pp 準確率**、**-30.9 pp 錯字漏網**、`0` 吞句頭、重點覆核僅 `~8.9 秒` |
| **場景 C：遠場 5–7 人大會議室（300 秒）** | 極低音量（raw RMS `~0.0026`）加室內殘響 | 標準 Batch：**34.9% 準確率**、**54.0% 英文召回** | **66.5%–67.5% 準確率**、**85.0% 英文召回**（即時＋兩段式 `-20 LUFS` 響度平衡覆核） | **+31.6～+32.6 pp 準確率**、**+31 pp 英文召回**、`0.0%` 漏網、`~8.9 秒`覆核 |

---

## 二、廣東話與中英夾雜 ASR 6 大工程避坑教訓

機器可讀清單：[`data/anti_patterns.json`](./data/anti_patterns.json)

1. **短連線輪換（116 秒）令講者人數暴增至 160 人**：改為 `900s` 長工作階段＋`90s` 心跳租約，斷線重連不清空已確認對話。
2. **開啟無約束 99 語種自動偵測會把廣東話幻覺成越南語**：明確鎖定 `language_code=yue`＋輔助 `en`，關閉廣東話串流的無約束 `multilang_mode=true`。
3. **VAD 靜音門檻壓低於 `0.95s` 會截斷廣東話句頭並漂移成普通話詞彙**：鎖定校準參數（`1.15s` / `200ms` / `0.55`），達成 `0` 句頭遺失。
4. **直接在 Batch ASR 層塞中英混雜熱詞（Keyterms）會引發耶魯拼音（Yale Romanization）大爆發與 `+20%` 成本**：改把專有名詞校正移至轉錄後、結合會前 PDF／PPT 文件上下文的 LLM 精修層。
5. **激進即時自動增益（AGC）會扭曲英文清擦音，令英文召回暴跌 12.6–16.3 pp**：改以保守即時增益防止削波，會後再用兩段式 `-20 LUFS` 響度正規化修復低音量遠場片段。
6. **非對稱 Bigram 去重會吞掉整句 50 字發言**：改用雙邊至少 `6` 字的**對稱 Bigram 重疊率**搭配嚴格時間重疊條件（`start < prev.end`）。

---

## 三、開源廣東話＋中英夾雜評分腳本

零外部套件依賴（Python 3.9+ 標準函式庫即可執行）：

```bash
# 執行單元測試
python3 -m unittest discover -s eval -v

# 針對 {reference, hypothesis} JSON 測試樣本跑 5 項診斷指標
python3 eval/score_cantonese_asr.py eval/sample_fixtures.json
```

---

## 延伸閱讀與完整指南

- **完整互動實測報告**：[2027 香港廣東話與中英夾雜 AI 會議轉錄實測基準](https://workprompt.app/benchmarks/cantonese-asr/)
- **廣東話口語轉書面語實戰指南**：[香港廣東話會議口語轉書面語範本與實戰教學](https://workprompt.app/guides/cantonese-spoken-to-formal-minutes/)
- **Mac 免裝 BlackHole 系統聲雙軌錄音**：[Mac 免裝虛擬聲卡錄製 Zoom / Teams 系統聲教學](https://workprompt.app/guides/record-zoom-teams-mac-without-blackhole/)
- **免費試用 WorkPrompt（Mac / iPhone / iPad / Web 送 60 分鐘）**：[workprompt.app](https://workprompt.app/)
