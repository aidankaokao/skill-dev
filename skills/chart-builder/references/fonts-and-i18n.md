# matplotlib 中文字型（避免標籤變方框）

matplotlib 預設字型不含中文字，中文標題/標籤會顯示成 □□□。`render_chart.py` 會自動嘗試
挑一個系統已安裝的 CJK 字型；若仍是方框，代表系統沒有可用的中文字型，依下面安裝。

## 腳本會嘗試的字型（依序）

`Noto Sans CJK TC` → `Noto Sans CJK SC` → `Microsoft JhengHei` → `PingFang TC`
→ `WenQuanYi Zen Hei` → `Arial Unicode MS`。任一存在即採用，並關閉負號變方框
（`axes.unicode_minus = False`）。

## 安裝中文字型

- **Ubuntu / Debian**：
  ```bash
  sudo apt-get install fonts-noto-cjk
  ```
- **其他**：下載思源黑體（Noto Sans CJK）或文泉驛正黑，安裝到系統字型目錄。

安裝後可能要清 matplotlib 字型快取：刪除 `~/.cache/matplotlib` 後重跑。

## plotly

plotly 的中文顯示依賴瀏覽器字型，通常不需額外處理。若特定字型有需求，可在 spec 之外自行於
`update_layout(font=...)` 設定（本 skill 未開放該參數，需要時再擴充）。
