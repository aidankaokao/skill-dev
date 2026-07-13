# CSV 進階處理提示

`SKILL.md` 只涵蓋一般情況；遇到下列狀況時參考本文件。

## 分隔符號不是逗號

有些檔案用 `;`、Tab、`|` 分隔。用 `--delimiter` 指定：

```bash
python scripts/summarize.py data.tsv --delimiter $'\t'
python scripts/summarize.py data.csv --delimiter ';'
```

## 編碼問題

腳本預設用 `utf-8-sig`（可容忍 BOM）。若讀取時出現亂碼或 `UnicodeDecodeError`：

1. 先用 `file -i <檔案>` 或 `chardetect <檔案>` 判斷編碼。
2. 常見的中文舊檔為 `big5` 或 `cp950`，可先轉檔：
   ```bash
   iconv -f big5 -t utf-8 old.csv > data.csv
   ```

## 沒有標題列的 CSV

`summarize.py` 假設第一列是欄位名稱。若檔案沒有標題列，先手動加一列欄位名，或改用 `csv.reader` 版本（可自行擴充腳本）。

## 非常大的檔案

腳本會把整份資料讀進記憶體。若檔案超過數百 MB，建議：

- 先用 `head -n 10000 big.csv > sample.csv` 取樣後再摘要，或
- 改寫腳本為逐列串流統計（本範例未實作）。

## 型別判斷的邊界情況

- 欄位若「全部是數字」才會判為 `number`，否則視為 `text`。
- 郵遞區號、電話、帶前導零的 ID 可能被誤判為數字；摘要時要留意這類語意型別。
