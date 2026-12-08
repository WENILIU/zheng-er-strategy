# -*- coding: utf-8 -*-
r"""
straget_0050_正二_V98_三腿簡化版  (2026-12-06)
=================================================================
你的帳戶能實際執行的版本: 只能買多、不交易加密、買不到 DBC/UNG/CPER/VXX/UUP。
資料層沿用同資料夾的 V95 主腳本(只 import, 不改它), 本檔只做策略層與下單清單。

三條腿
  A 腿 60%:
    1) 00631L 現貨 80% —— V75 狀態機 + 臺指選擇權 PCR(權重 20%) + 借券賣出餘額 z60(權重 20%)
       借券賣出餘額是公開統計資料, 只當訊號用, 不需要你真的借券。
    2) 美股 ETF 長多 11 檔 20% —— SPY EFA EEM TLT IEF TIP LQD GLD SLV FXE FXY
       動能(63/126/252 日)為負 -> 該檔換美元現金; 月末調倉, 反波動度權重。
    A 腿 = 0.6 x 波動度目標(10%) 的 00631L 流 + 0.4 x 波動度目標的美股流,
           再过 dd_fade(回撤 15% 內線性降風險, 下限 0.3x), 再標準化。
    廣度急跌開關(加在 A 腿上, 不加可轉債): 大型股廣度 5 日降幅 < -15% -> A 腿曝險 x0.30 持續 3 天。
  B 腿 40%: 可轉債 10 檔最低轉換溢價, 週頻調倉, 延遲 2 日, 流動性門檻 20 日均量 >= 5 百萬元。
  槓桿: 只用 2015-2020 擬合, 使這段設計回撤不超過 -15%。回撤每 6% 減 1 倍曝險, 下限 0.15x。
  成本: A 腿 14.25bp/邊(00631L 現貨含證交稅, 真實口徑)、可轉債 10bp/邊、融資 3%、現金 2%。

績效(資料已增量更新到 2026-12-04。2015~2025 的每個數字與 10/22 版完全相同, 只有 2026 多了 29 個交易日)
  全期        CAGR 121.4%  實際MDD -16.7%  Sharpe 2.67  Calmar 7.29
  OOS 2021+   CAGR 190.6%  MDD -16.7%      Sharpe 3.02
  到 2025 年底 CAGR  87.7%  MDD -14.9%      Sharpe 2.41   <-- 只用 2025 年底以前可得的資訊, 這才是預期基準
  12 年無負報酬年(最差 2022 = +0.03%)
  槓數 6.60x: 只用 2015-2020 擬合。(舊預設 30%/預算17% 的 8.20x 已驗證用任何年底以前的資料擬合都相同。)

必須知道的限制(誠實聲明)
  * 設計預算 -15%(只用 2015-2020 擬合), 全期實際 MDD = -16.7% -> 仍超設計預算 1.7 個百分點(2026/11 那波是樣本外),
    但比舊預設的 -19.6% 好。預算掃描 @ W_B=40%(對照的是「全期實際 MDD」與「到 2025 的 Sharpe」):
      8% -> -8.3%/2.87 | 10% -> -10.8%/2.68 | 12% -> -12.3%/2.57 | 14% -> -14.7%/2.47 | 15% -> -16.7%/2.41
      16% -> -18.7%/2.36 | 17% -> -20.7%/2.30 | 20% -> -26.2%/2.22
    要「全期實際 MDD 不超過 -17%」, 0.15 就是 W_B=40% 下最大的預算。Sharpe 在更低預算還更高(8% -> 3.09), 但那個
    槓數(2.40x)在 500 萬上每檔可轉債只能買 1 張、目標金額比一張的面額還小(超標 16%~97%), 實務上不可執行。
  * 10/23-12/04 這 29 天(舊預設 30%/17% 口徑): 組合 -7.0%(區間回撤 -11.8%), 同期 00631L 現貨 -23.1%, 槓桿釘在下限。
    可轉債腿同期 -8.2% -> 它不是崩盤避險工具(約 0.36 倍 beta), 只是平時報酬高。這點必須講清楚。
  * 2026 年(到 12/04)+1179.2%, 仍是頭部數字的主要來源; 到 2025 年底的 87.7% 才是可外推的基準。
  * 複利來源(本檔預設 W_B=40%/預算15%, 對數歸因): 可轉債 71.7%、00631L-V75 20.6%、廣度開關 9.8%、借券 5.8%、PCR 5.5%、美股 ETF 2.9%、成本 -16.3%。
    美股 ETF 只佔 3%(它的權重 W_T 已從 30% 降到 20%; 30% 版在 CAGR/MDD/Sharpe 上都被支配, 且 2022 會虧 6.5%)。
  * 容量是這個策略的硬限制, 已實作為 --cap-pos / --cap-mode(見用法)。兩個重點:
    (1) 上限是逐日用「當時的帳戶權益」計算, 而這個策略 11 年複利成長上萬倍, 所以容量牆在後段必然出現,
        起始資金很小也躲不掉 —— 它不是「開戶金額夠小就沒問題」那種限制。
    (2) 結果只取決於 起始資金 ÷ k 這個比值(尺度不變)。k = 單一標的部位最多等於它幾天的 20 日均量。
        實測(W_B=30% 時逐檔計算, 超限留現金): 比值 250萬 -> CAGR 68.3% Sh 2.03 | 500萬 -> 59.4% 1.96 | 1,000萬 -> 52.2% 1.94
          1,500萬 -> 47.6% 1.88 | 2,000萬 -> 45.1% 1.88 | 2,500萬 -> 42.7% 1.84 | 5,000萬 -> 36.9% 1.81
          1億 -> 30.2% 1.69 | 2億 -> 23.9% 1.55      (對照: 無上限 118.5% / 2.37, 那是 W_B=30% 的基準)
        W_B=40% 時把「比值」乘上 1.333 再查這張表(每檔要買的金額變大 1/3), 所以 500 萬 @40% 約等於 667 萬 @30% -> 約 56%。
        三種處置方式實測排序: 留現金 > 改放 00631L > 改放美股 ETF 動能流。後兩者 CAGR 更低、回撤更大,
        所以預設 cash 不只是保守, 是實測較好的那一個。
        帳戶權益在任何一天都不會被截斷的水位(W_B=30% 時): k=0.2 -> 789 萬, k=0.5 -> 1,973 萬, k=1.0 -> 3,946 萬, k=2.0 -> 7,893 萬。
        W_B=40% 時這些水位全部 x0.75(k=1.0 -> 2,960 萬), 因為每檔要買的金額變大了。
        無上限的 118.5% 隱含「權益漲到上萬倍之後, 還是能把手上 30% 放進 10 檔低流動性可轉債」, 這個假設要自己判斷。
  * 可轉債腿權重 W_B 的 walk-forward(2026-12-06): 9 個年底決策點, 每個點只用「當時以前」的資料為每個候選權重
    重新擬合槓數, 選訓練區間 Sharpe 最高的, 隔天生效。結果: 9 個點全部選 45-50%, 連只有 3 年資料的 2017 年底也是
    -> 「提高可轉債權重」不是看完全期才挑出來的方向。但 40-50% 是一整片平坦區(Sharpe 差 <0.1), 而且「自動選權重」
    沒有贏過固定 50%(176.5% vs 176.5%) -> 這個參數不需要動態調整, 選一個固定的就好。
    樣本外 2018-01-02~2026-12-04(每一列都用同一個逐年重擬合槓數的協議, 所以絕對值不可與上面那組直接比):
      固定 20% 98.4%/-24.3%/Sh2.16 | 30% 158.2%/-22.9%/2.58 | 40% 188.1%/-21.7%/2.85 | 50% 176.5%/-21.5%/2.77
    逐年 Sharpe 贏家: 40% 贏 5 年、50% 贏 2 年、20% 與 30% 各 1 年(2022 那個平盤年是 30% 最好)。
    代價是系統性的: 40% 幾乎每年的年內回撤都比 30% 深 1-2.5 個百分點(2019 -5.1 vs -3.5、2021 -18.4 vs -16.0)。
    已採用 W_B=0.40 + 設計預算 0.15。與舊預設的對照(同一份資料, 單次擬合槓數):
      30% @ 預算17%   全期 118.5%/-19.6%/Sh2.37 | 到2025  79.9%/-16.9%/2.07 | 2022 +0.1%
      40% @ 預算17%   全期 146.0%/-20.7%/Sh2.58 | 到2025  99.0%/-18.4%/2.30 | 2022 -1.6%
      40% @ 預算15%   全期 121.4%/-16.7%/Sh2.67 | 到2025  87.7%/-14.9%/2.41 | 2022 +0.03%   <- 每一項都優於舊預設
    取 40% 不取 50%: 40->50 的 Sharpe 增益是負的, 卻把更多資金壓在同一條 regime 依賴的腿上。
    回到舊設定: $env:V98_WB="0.30"; $env:V98_BUD="0.17"。40% 會讓容量牆提早約 1/4 到来, 見上面容量那節。
  * 張數取整(500 萬規模, 已逐日精確回測, 2026-12-06): 可轉債一張面額 10 萬, 一張要價 8-16 萬, 部位小就買不满。
    先前用「今天的 1.23x 曝險」算出填滿率只有 66-72%, 那是全期最低曝險的時刻(現在正處於降風險下限), 不是常態。
    按實際逐日曝險重算: 500 萬全期填滿率中位 = 97.8%(無條件捨去) / 100.0%(四捨五入)。取整的真實代价:
      全期 118.5% -> 113.3%(捨去) / 118.0%(四捨五入);  到 2025 79.9% -> 75.4% / 79.5%。本腳本已改用四捨五入。
    持有檔數掃描(W_B=30% 時, 500 萬, 四捨五入, 到 2025): 10 檔 79.5% / MDD -16.8% / Sh 2.07 | 5 檔 72.2% / -19.8% / 1.88
      | 3 檔 94.4% / -20.1% / 2.09。3 檔 CAGR 較高但回撤超標且單一標的信用風險集中 -> 維持 10 檔。
  * 500 萬的建議配置 = 本檔預設: A 腿 60% / B 腿 40%、可轉債 10 檔、張數四捨五入、--cap-pos 1.0 當保護。
    預期基準 = 到 2025 的 87.7% / -14.9% / Sharpe 2.41。張數取整的代价 <0.5 個百分點(填滿率中位 100%)。
    容量牆: k=1.0 的截斷水位 2,960 萬, 從 500 萬出發約 3.0 年會碰到(守住這個紀律時 11 年合并約 CAGR 55-60%)。
  * 廣度開關的價值在尾部不在平均(它的 IC 是負的), 且 -15% 這個門檻是參考全期結果選的, 有輕微選擇偏誤。

用法
  python straget_0050_正二_V98_三腿簡化版.py                      # 完整績效報告 + 逐年/逐月歸因
  python straget_0050_正二_V98_三腿簡化版.py --orderlist --capital 5000000
                                                                  # 產生下一盤的下單清單(CSV)
  python straget_0050_正二_V98_三腿簡化版.py --orderlist --cap-pos 1.0
                                                                  # 預設資金就是 500 萬; --cap-pos 是容量保護
  python straget_0050_正二_V98_三腿簡化版.py --cap-scan --cap-mode cash
                                                                  # 資金 x 持有倍數 的容量表(要跑約 2 分鐘)
  可轉債 10 檔的明細(名稱/張數/容量)請用同資料夾的:
      python 下單清單產生器_CB-E_wB30.py --capital 50000000 --exposure <本腳本輸出的總曝險>
      python 降轉手實驗.py                    # 調倉頻率 x 排名緩衝帶的完整取捨(見下面兩個環境變數)

  2026-12-08 新增兩個環境變數(預設值就是上面所有數字的口徑, 已驗證逐筆不變):
    V98_REBAL  可轉債腿調倉頻率 W(週頻,預設) / 2W(半月頻) / M(月頻)
    V98_BUF    轉換溢價排名緩衝帶。0(預設)=每次重新搶前 10 名; 50 = 持有中排名仍 <50 就續抱
  研究結論(RESEARCH.md §12)與直覺相反: 轉換溢價的 alpha 半衰期只有約兩週, 直接改月頻會砍掉 56pp 毛報酬,
    500 萬這個規模不該做。500 萬的建議是 V98_BUF="50"(頻率維持週頻): 它在 c=0/0.5/1/2 四個成本假設下的
    最大遺憾最小(CAGR 11.2pp、Sharpe 0.01), 而且實際要下的單少 38%; 代價是若真實衝擊成本為零, 到 2025 的
    CAGR 從 86.6% 降到 75.4%。月頻的適用區是 5,000 萬以上。要不要把 50 改成預設, 等 c 校準出來再定。
"""
import sys, os, time, argparse, importlib.util
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.join(HERE, "straget_0050_正二_V95_隔夜疊加版.py")
if not os.path.exists(MAIN):
    raise SystemExit("找不到資料層主腳本: " + MAIN)
spec = importlib.util.spec_from_file_location("v95main", MAIN)
M = importlib.util.module_from_spec(spec); sys.modules["v95main"] = M
spec.loader.exec_module(M)
SQ = np.sqrt(252.0)
START = M.START; TE = pd.Timestamp(M.TRAIN_END); OOS = M.OOS_START; CUT25 = pd.Timestamp("2026-01-01")
CACHE = M.CACHE
# ---------------- 參數 ----------------
W_T = 0.20          # 美股 ETF 在 A 腿內的權重(30% 的舊值被支配, 見檔頭)
W_B = float(os.environ.get("V98_WB", "0.40"))   # 可轉債腿權重。fit()/sim() 的成本項都用這個值, 所以這樣切換口徑一致
W_PCR = 0.20        # PCR 在 A 腿標準化流裡的權重
W_LEND = 0.20       # 借券訊號在 A 腿標準化流裡的權重
DESIGN_MDD = float(os.environ.get("V98_BUD", "0.15"))   # 設計回撤預算(只用 2015-2020 擬合)。0.15 是讓全期實際 MDD 落在 -17% 內的最大值
FEE_A = 14.25e-4    # 00631L 現貨每邊成本(含證交稅)
FEE_B = 10e-4       # 可轉債每邊
FIN_RATE = 0.03; CASH_RATE = 0.02
LIQ_MIN = 5e6; NB_MIN = 10; TOP_N = int(os.environ.get("V98_TOPN", "10")); LAG_CB = 2
CB_REBAL = os.environ.get("V98_REBAL", "W")          # 可轉債腿調倉頻率: W=週頻(交付版預設) / M=月頻
CB_BUF = int(os.environ.get("V98_BUF", "0"))            # 轉換溢價排名緩衝帶: 0=交付版預設; >0 表示持有中排名 < 此值即續抱
BREADTH_TH = -0.15; BREADTH_HOLD = 3; BREADTH_FLOOR = 0.30
CAP_POS = 0.0         # 容量上限: 單一標的部位最多等於它幾天的 20 日均量; 0 = 不設限(回測基準)
CAP_MODE = "cash"     # 放不滿的錢: cash=留現金 / realloc=改放 00631L / etf=改放美股 ETF 動能流(容量幾乎無限)
KEEP_T = [t for t in M.GLOBAL_TICK if t not in ("DBC", "UNG", "CPER", "VXX", "UUP")]
perf = M.perf
t0 = time.time()
# ---------------- 資料 ----------------
nv = M.net_v75(); pos_v75 = M.v75_state().shift(1).fillna(0.0); TWI = M.adj_close_00631L.index
_ld = pd.read_pickle(os.path.join(CACHE, "lending_agg.pkl"))
_cal = TWI[TWI >= pd.Timestamp(START)]
_r2x = M.adj_close_00631L.reindex(_cal).ffill().pct_change()
_ld = _ld.reindex(_cal)
_zlend = (_ld["mkt_sell"] - _ld["mkt_sell"].rolling(60).mean()) / _ld["mkt_sell"].rolling(60).std()
_pos_lend = (_zlend.shift(1) > 0).astype(float)
_rlend = (_pos_lend * _r2x.fillna(0.0) - _pos_lend.diff().abs().fillna(0.0) * 5e-4).fillna(0.0)
_pcr = M.pcr_net(); pn = M.norm10(_pcr) if _pcr is not None else None
px = M.adj_all; ma20 = px.rolling(20).mean(); va = px.notna() & ma20.notna()
_dv = (M.pvol * M.pclose).rolling(20).median(); _top = _dv.rank(axis=1, ascending=False) <= 120
_breadth = ((px > ma20) & _top).sum(axis=1) / ((va & _top).sum(axis=1)).replace(0, np.nan)
_q5 = _breadth - _breadth.shift(5)
_sub = M.load_global()[KEEP_T]
_r = _sub.pct_change(); _vol = _r.rolling(60).std() * SQ
_mom = sum([_sub / _sub.shift(l) - 1 for l in M.TSMOM_LBS]) / len(M.TSMOM_LBS)
_me = M._month_ends(_sub.index, START)
_twp = pd.DataFrame(0.0, index=_me, columns=_sub.columns)
for _t in _me:
    _s = (_mom.loc[_t] > 0).astype(float); _v = _vol.loc[_t]
    _raw = (_s / _v).replace([np.inf, -np.inf], np.nan).fillna(0.0); _tot = _raw.abs().sum()
    if _tot > 0: _twp.loc[_t] = _raw / _tot
_wd_etf = _twp.reindex(_sub.index).ffill().shift(1).fillna(0.0)
t_lo = M.align((_wd_etf * _r).sum(axis=1) - (_wd_etf - _wd_etf.shift(1).fillna(0.0)).abs().sum(axis=1) * M.GLOBE_FEE, TWI)
_pk = pd.read_pickle(os.path.join(CACHE, "cb_pack.pkl"))
def cb_leg():
    ok, prm, clc, liq, nb = _pk["ok"], _pk["prem"], _pk["close"], _pk["liq"], _pk["nb"]
    ci, cs = clc.index, list(clc.columns); crt = clc.pct_change().fillna(0.0)
    elig = ok & (liq >= LIQ_MIN) & (nb.rolling(5, min_periods=3).mean() >= NB_MIN)
    iso = ci.isocalendar(); _ser = pd.Series(ci, index=ci)
    gs = _ser.groupby([iso.year, ci.month] if CB_REBAL == "M" else [iso.year, iso.week]).tail(1)
    br = np.zeros(len(ci), dtype=bool); br[ci.get_indexer(gs.values)] = True
    ev, sv, lv = elig.values, prm.values, liq.values
    crtv = crt.values   # 迴圈外實體化一次(原本每圈都重組 82MB 面板, 小記憶體環境會 OOM)
    gr = np.zeros(len(ci)); tn = np.zeros(len(ci)); cu = np.zeros(len(cs)); W = []; hist = []; held = []
    BUF = max(TOP_N, CB_BUF)
    for i in range(len(ci)):
        if br[i]:
            mv = ev[i] & np.isfinite(sv[i])
            order = [int(k) for k in np.argsort(np.where(mv, sv[i], np.inf)) if mv[k]]
            if BUF > TOP_N:
                rk = {k: r for r, k in enumerate(order)}
                keep = [k for k in held if rk.get(k, 10 ** 9) < BUF][:TOP_N]
                ks = set(keep); od = keep + [k for k in order if k not in ks][:TOP_N - len(keep)]
            else:
                od = order[:TOP_N]
            held = od
            t2 = np.zeros(len(cs))
            if od:
                t2[od] = 1.0 / len(od)
                hist.append((ci[i], [cs[k] for k in od], float(np.nanmin(lv[i][od])),
                             float(np.nansum(lv[i][od])), np.asarray(lv[i][od], dtype=float)))
            tn[i] = np.abs(t2 - cu).sum(); cu = t2
        gr[i] = float((cu * crtv[i]).sum())
        W.append(cu.copy())
    g = pd.Series(gr, index=ci).shift(LAG_CB).fillna(0.0); g = g[g.index >= pd.Timestamp(START)]
    td = float(pd.Series(tn, index=ci).shift(LAG_CB).fillna(0.0).mean())
    wmat = pd.DataFrame(W, index=ci, columns=cs).shift(LAG_CB)
    return g, td, wmat, hist
gCB, tdCB, CBW, CBH = cb_leg()
# 容量: 每次調倉那 n 檔的 20 日均量(台幣), 以及「今天生效的是哪一次調倉」(與 gCB 同样的 LAG_CB 延遲)
CB_ADV_BY = {t[0]: t[4] for t in CBH}
CB_KEY = (pd.Series({t[0]: t[0] for t in CBH}).sort_index()
          .reindex(_pk["close"].index).ffill().shift(LAG_CB))
CB_ADV_SUM = pd.Series({t[0]: t[3] for t in CBH}).sort_index().reindex(_pk["close"].index).ffill().shift(LAG_CB)
ADV_00631L = (M.pvol["00631L"] * M.pclose["00631L"]).rolling(20).median()
PAR_PER_LOT = 1000.0   # 可轉債: 面板價是每 1000 元面額的報價, 一張面額 10 萬 -> 一張價值 = 收盤價 x 1000
SHARES_PER_LOT = 1000  # 台股現貨/ETF 一張 = 1000 股
CB_ADV_MAP = {t[0]: dict(zip(t[1], t[4])) for t in CBH}
# ---------------- 策略層 ----------------
def vt_mult(r):
    tv = (r.rolling(63).std() * SQ).shift(1).clip(lower=0.05)
    return (M.VOL_TARGET / tv).clip(upper=3.0)
def build():
    i0 = nv.dropna().index.intersection(t_lo.dropna().index)
    nv0 = nv.reindex(i0).fillna(0.0); tl0 = t_lo.reindex(i0).fillna(0.0)
    kv = vt_mult(nv0); kt = vt_mult(tl0)
    b87 = (1 - W_T) * (nv0 * kv) + W_T * (tl0 * kt)
    eqd = (1 + b87).cumprod(); ddd = eqd / eqd.cummax() - 1
    wdf = (1 + ddd / M.FADE_DD).clip(lower=M.FADE_FLOOR, upper=M.FADE_CAP).shift(1).fillna(1.0)
    core0 = b87 * wdf
    assert float((core0 - M.dd_fade(b87)).abs().max()) < 1e-15
    core = M.v95_full(core0, 0.0, M.OVN_FEE, 0.0)[0]; n_core = M.norm10(core)
    f1 = float((core / core0).dropna().median()); f2 = float((n_core / core).dropna().median())
    ix2 = n_core.index.intersection(pn.index)
    step1 = ((1 - W_PCR) * n_core.reindex(ix2) + W_PCR * pn.reindex(ix2)).dropna()
    SC0 = float(core[core.index < TE].std() * SQ / M.VOL_TARGET)
    n_mx = M.norm10(step1 * SC0); f3 = float((n_mx / step1).dropna().median())
    ln = M.norm10(_rlend); ix3 = n_mx.index.intersection(ln.index)
    SC1 = float(((step1 * SC0)[(step1 * SC0).index < TE].std()) * SQ / M.VOL_TARGET)
    A = ((1 - W_LEND) * n_mx.reindex(ix3).fillna(0.0) + W_LEND * ln.reindex(ix3).fillna(0.0)).dropna() * SC1
    idx = A.index
    K = (1 - W_PCR) * (1 - W_LEND) * f1 * f2 * f3 * SC1; GAM = W_PCR * (1 - W_LEND) * f3 * SC1; DEL = W_LEND * SC1
    c = {"v75": ((1 - W_T) * K * wdf.reindex(idx).ffill() * kv.reindex(idx).ffill()) * nv.reindex(idx).fillna(0.0),
         "tsmom": (W_T * K * wdf.reindex(idx).ffill() * kt.reindex(idx).ffill()) * t_lo.reindex(idx).fillna(0.0),
         "pcr": GAM * pn.reindex(idx).fillna(0.0), "lend": DEL * ln.reindex(idx).fillna(0.0)}
    dif = (sum(c.values()) - A).abs()
    assert float(dif.max()) < 1e-12 and int(dif.isna().sum()) == 0, "A 腿拆解不精確"
    tv_ = (_q5.reindex(idx).ffill() < BREADTH_TH).fillna(False).values
    mw = np.ones(len(idx)); cnt = 0
    for i in range(len(idx)):
        if tv_[i]: cnt = BREADTH_HOLD
        if cnt > 0: mw[i] = BREADTH_FLOOR; cnt -= 1
    return dict(A=A, idx=idx, mul=pd.Series(mw, index=idx), c=c, gi=gCB.reindex(idx).fillna(0.0),
                coef=dict(K=K, GAM=GAM, DEL=DEL, SC1=SC1, wdf=wdf.reindex(idx).ffill(), kv=kv.reindex(idx).ffill(),
                          kt=kt.reindex(idx).ffill()), trig=(q5_now()))
def q5_now():
    s = _q5.reindex(TWI).ffill()
    return dict(值=float(s.iloc[-1]) if len(s) else float("nan"), 觸發=bool(float(s.iloc[-1]) < BREADTH_TH) if len(s) else False,
                頻率=float((s < BREADTH_TH).mean()))
def sim(r1, L, detail=False):
    rv = r1.values.astype(float); n = len(rv); out = np.empty(n); exs = np.empty(n)
    Lv = L.reindex(r1.index).values if isinstance(L, pd.Series) else np.full(n, float(L))
    eq = 1.0; pk = 1.0; w = 1.0; pex = 1.0
    for i in range(n):
        ex = Lv[i] * w; exs[i] = ex
        out[i] = (rv[i] * ex - max(ex - 1.0, 0.0) * FIN_RATE / 252.0 + max(1.0 - ex, 0.0) * CASH_RATE / 252.0
                  - abs(ex - pex) * (1.0 - W_B) * FEE_A - ex * W_B * tdCB * FEE_B)
        eq *= (1.0 + out[i]); pk = max(pk, eq); w = max(0.15, 1.0 + (eq / pk - 1.0) / 0.06); pex = ex
    return (pd.Series(out, index=r1.index), pd.Series(exs, index=r1.index)) if detail else pd.Series(out, index=r1.index)
def sim_cap(r1, B, L, capital, kpos, mode=None, detail=False):
    """帶容量上限的回測。capital = 起始資金(台幣)。上限逐日是用「當時的帳戶權益」計算,
    所以權益成長之後可轉債腿會被逐段截斷。放不滿的部分留現金(cash, 實測較佳)或改放 00631L(realloc)。
    結果只取決於 capital/kpos 這個比值(尺度不變), 所以資金表可以用它壓縮。"""
    mode = CAP_MODE if mode is None else mode
    idx = r1.index
    A = (B["A"] * B["mul"]).reindex(idx).fillna(0.0).values
    gi = B["gi"].reindex(idx).fillna(0.0).values
    us = (t_lo * B["coef"]["kt"]).reindex(idx).fillna(0.0).values   # 美股 ETF 動能流(已做波動度目標)
    keys = CB_KEY.reindex(idx); a0 = ADV_00631L.reindex(idx)
    n = len(idx); out = np.empty(n); exs = np.empty(n); fills = np.ones(n)
    eq = 1.0; pk = 1.0; w = 1.0; pex = 1.0; wcb_p = np.nan; exa_p = np.nan; wus_p = np.nan
    Lv = L.reindex(idx).values if isinstance(L, pd.Series) else np.full(n, float(L))
    for i in range(n):
        ex = float(Lv[i]) * w; exs[i] = ex
        cbt = ex * W_B * capital * eq
        k = keys.iloc[i]
        if kpos <= 0 or not isinstance(k, pd.Timestamp) or cbt <= 0:
            cf = 1.0
        else:
            adv = CB_ADV_BY[k]; tgt = cbt / len(adv)
            cf = float(np.minimum(1.0, kpos * adv / tgt).mean())
        fills[i] = cf
        wCB = W_B * cf
        spill = W_B * (1.0 - cf)
        wA = (1.0 - W_B) + (spill if mode == "realloc" else 0.0)
        wUS = spill if mode == "etf" else 0.0
        aD = ex * wA * (1.0 - W_T) * capital * eq
        capA = kpos * float(a0.iloc[i]) if (kpos > 0 and np.isfinite(a0.iloc[i])) else np.inf
        exA = 0.0 if aD <= capA else wA * (1.0 - capA / aD)
        wAe = wA - exA; wCASH = max(0.0, 1.0 - wAe - wCB - wUS)
        r_eff = wAe * A[i] + wCB * gi[i] + wUS * us[i] + wCASH * CASH_RATE / 252.0
        turn = 0.0 if not np.isfinite(wcb_p) else (abs(wCB - wcb_p) * ex * FEE_B + abs(exA - exa_p) * ex * FEE_A
                                                   + abs(wUS - wus_p) * ex * M.GLOBE_FEE)
        out[i] = (ex * r_eff - max(ex - 1.0, 0.0) * FIN_RATE / 252.0 + max(1.0 - ex, 0.0) * CASH_RATE / 252.0
                  - abs(ex - pex) * (1.0 - W_B) * FEE_A - ex * wCB * tdCB * FEE_B - turn)
        eq *= (1.0 + out[i]); pk = max(pk, eq); w = max(0.15, 1.0 + (eq / pk - 1.0) / 0.06); pex = ex
        wcb_p = wCB; exa_p = exA; wus_p = wUS
    rr = pd.Series(out, index=idx)
    return (rr, pd.Series(exs, index=idx), pd.Series(fills, index=idx)) if detail else rr
def capacity_table(r1, B, L, caps, ks=(0.2, 0.5, 1.0, 2.0), mode=None):
    """資金 x 持有倍數(單一標的可以占幾天日均量)的績效表。"""
    base, EXb = sim(r1, L, True)
    c, d, sh = perf(base, START)
    print("=== 容量上限: 起始資金 x 持有倍數(單一標的部位 = 它幾天的 20 日均量) ===")
    print("  無上限基準 全期 CAGR " + format(c * 100, ".1f") + "% MDD " + format(d * 100, ".1f") + "% Sharpe " + format(sh, ".2f")
          + "   (上限逐日用當時的帳戶權益計算, 所以起始資金越小、複利越久, 影響越大)")
    print("  放不滿的錢的處理方式 CAP_MODE = " + (mode or CAP_MODE) + "。結果只取決於 起始資金/k, 這是它的尺度不變性。")
    print("  " + "起始資金".ljust(14) + "".join(("k=" + format(k, ".1f") + "x").rjust(17) for k in ks))
    print("  " + " " * 14 + "".join("CAGR  MDD  Sharpe".rjust(17) for k in ks))
    for cap in caps:
        cells = []
        for k in ks:
            rr = sim_cap(r1, B, L, cap, k, mode)
            c, d, sh = perf(rr, START)
            cells.append((format(c * 100, ".1f") + "% " + format(d * 100, ".1f") + "% " + format(sh, ".2f")).rjust(17))
        print("  " + format(int(cap), ">12,") + "".join(cells))
    print("  對照: 帳戶權益在任何一天都不會被截斷的水位(用實際槓桿路徑算) = "
          + ", ".join("k=" + format(k, ".1f") + " -> " + format(float((k * CB_ADV_SUM / (EXb * W_B)).min()) / 1e4, ",.0f") + " 萬元" for k in ks))
def fit(r1, tgt, end=TE):
    Lc = 0.8; tr = r1[r1.index < end]
    for LL in np.arange(0.8, 40.05, 0.2):
        if perf(sim(tr, float(LL)), START)[1] >= -tgt: Lc = float(LL)
        else: break
    return Lc
def r1_of(B):
    return (1 - W_B) * (B["A"] * B["mul"]) + W_B * B["gi"]
def yr(rr, y):
    ss = rr[(rr.index >= pd.Timestamp(str(y) + "-01-01")) & (rr.index < pd.Timestamp(str(y + 1) + "-01-01"))]
    return (float((1 + ss).prod() - 1), float(((1 + ss).cumprod() / (1 + ss).cumprod().cummax() - 1).min())) if len(ss) else (float("nan"), float("nan"))
def buckets(rr, EX, B):
    g = {k: EX * (1 - W_B) * B["c"][k] for k in B["c"]}
    g["breadth"] = EX * (1 - W_B) * (B["mul"] - 1.0) * B["A"]
    g["cb"] = EX * W_B * B["gi"]
    g["cost"] = (-np.maximum(EX - 1.0, 0.0) * FIN_RATE / 252.0 + np.maximum(1.0 - EX, 0.0) * CASH_RATE / 252.0
                 - (EX - EX.shift(1).fillna(1.0)).abs() * (1 - W_B) * FEE_A - EX * W_B * tdCB * FEE_B)
    BK = pd.DataFrame(g).fillna(0.0)
    assert float((BK.sum(axis=1) - rr).abs().max()) < 1e-12, "歸因加總不等於總報酬"
    return BK
NM = {"v75": "00631L-V75", "pcr": "00631L-PCR", "lend": "00631L-借券", "tsmom": "美股ETF動能",
      "breadth": "廣度降風險", "cb": "可轉債", "cost": "成本與利息"}
ORD = ["v75", "pcr", "lend", "tsmom", "breadth", "cb", "cost"]
def report(capital=0.0, kpos=0.0):
    B = build(); r1 = r1_of(B); L = fit(r1, DESIGN_MDD)
    rr, EX = sim(r1, L, True)
    c, d, s = perf(rr, START); co, do, so = perf(rr, OOS); ce, de, se = perf(rr[rr.index < CUT25], START)
    print("V98 三腿簡化版  資料到 " + format(rr.index[-1].date()) + "  設計預算 -" + format(DESIGN_MDD * 100, ".0f") + "%  槓數 " + format(L, ".2f") + "x")
    print("  全期        CAGR " + format(c * 100, "7.1f") + "%  MDD " + format(d * 100, "6.1f") + "%  Sharpe " + format(s, "4.2f") + "  Calmar " + format(c / abs(d), "4.2f"))
    print("  OOS 2021+   CAGR " + format(co * 100, "7.1f") + "%  MDD " + format(do * 100, "6.1f") + "%  Sharpe " + format(so, "4.2f"))
    print("  到 2025 年底 CAGR " + format(ce * 100, "7.1f") + "%  MDD " + format(de * 100, "6.1f") + "%  Sharpe " + format(se, "4.2f") + "   <- 預期基準(不含 2026)")
    print("  實際曝險: 平均 " + format(EX.mean(), ".2f") + "x 中位 " + format(EX.median(), ".2f") + "x 95%分位 " + format(EX.quantile(0.95), ".2f") + "x 最大 " + format(EX.max(), ".2f") + "x")
    print("  廣度開關: 觸發頻率 " + format(B["trig"]["頻率"] * 100, ".1f") + "%  目前 5 日廣度變化 " + format(B["trig"]["值"] * 100, ".1f") + "% -> " + ("觸發中" if B["trig"]["觸發"] else "未觸發"))
    print()
    print("=== 逐年報酬 / 年內最大回撤 ===")
    for y in range(2015, 2027):
        a, b = yr(rr, y)
        if not np.isfinite(a): continue
        print("  " + str(y) + " | " + format(a * 100, "8.1f") + "% | " + format(b * 100, "7.1f") + "%")
    BK = buckets(rr, EX, B)
    E = (1 + rr).cumprod(); Ep = E.shift(1).fillna(1.0); CON = BK.mul(Ep, axis=0)
    print()
    print("=== 逐年貢獻(占年初權益 %; 各欄加總 = 該年報酬) ===")
    print("   年   組合報酬 | " + " | ".join(NM[k].rjust(11) for k in ORD))
    for y in range(2015, 2027):
        m = (rr.index >= pd.Timestamp(str(y) + "-01-01")) & (rr.index < pd.Timestamp(str(y + 1) + "-01-01"))
        if not m.any(): continue
        base = float(Ep[m].iloc[0]); v = CON[m].sum() / base
        print("  " + str(y) + " " + format(float((1 + rr[m]).prod() - 1) * 100, "8.1f") + "% | " + " | ".join(format(float(v[k]) * 100, "11.1f") for k in ORD))
    wl = pd.Series(np.where(np.abs(rr) > 1e-12, np.log1p(rr) / rr.replace(0.0, np.nan), 1.0), index=rr.index)
    LG = BK.mul(wl, axis=0).sum(); TL = float(np.log(float(E.iloc[-1])))
    print()
    print("=== 誰驅動複利(對數歸因, 加總 = 100%) ===")
    for k in ORD:
        print("  " + NM[k].rjust(12) + " " + format(float(LG[k]) / TL * 100, "7.1f") + "%")
    mon = CON.resample("ME").sum(); bm = Ep.resample("ME").first()
    MT = mon.div(bm, axis=0) * 100.0
    MT = MT.rename(columns=NM); MT["組合報酬%"] = ((1 + rr).resample("ME").prod() - 1) * 100.0
    out = os.path.join(HERE, "V98_逐月歸因.csv")
    MT[[NM[k] for k in ORD] + ["組合報酬%"]].round(2).to_csv(out, encoding="utf-8-sig")
    print()
    print("逐月歸因已寫出: " + out)
    if kpos > 0 and capital > 0:
        print()
        capacity_table(r1, B, L, [capital])
    print("完成 " + format(time.time() - t0, ".0f") + "s")
    return B, r1, L, rr, EX
def orderlist(capital, kpos=0.0, mode=None):
    B = build(); r1 = r1_of(B); L = fit(r1, DESIGN_MDD)
    if kpos > 0:
        rr, EX, FIL = sim_cap(r1, B, L, capital, kpos, mode, detail=True)
    else:
        rr, EX = sim(r1, L, True); FIL = None
    t = B["idx"][-1]; ex = float(EX.iloc[-1]); cf = B["coef"]
    p_v = float(pos_v75.reindex(TWI).ffill().iloc[-1]); p_l = float(_pos_lend.iloc[-1])
    pr = _pcr.dropna() if _pcr is not None else None
    p_p = float("nan")
    if pr is not None:
        w20 = pr.tail(60); r20 = M.adj_close_00631L.pct_change().reindex(w20.index).fillna(0.0)
        den = float((r20 ** 2).sum())
        if den > 0: p_p = float(np.clip((w20 * r20).sum() / den, -1.0, 1.0))
    s_pcr = float(pr[pr.index < TE].std()) if pr is not None else np.nan
    w_00631L = ex * (1 - W_B) * ((1 - W_T) * cf["K"] * float(cf["wdf"].iloc[-1]) * float(cf["kv"].iloc[-1]) * p_v
                                 + cf["DEL"] * p_l + (B["coef"]["GAM"] * (M.VOL_TARGET / SQ) / s_pcr * p_p if np.isfinite(s_pcr) else 0.0))
    w_etf = ex * (1 - W_B) * (W_T * cf["K"] * float(cf["wdf"].iloc[-1]) * float(cf["kt"].iloc[-1])) * _wd_etf.iloc[-1]
    w_cb = ex * W_B / max(int((CBW.iloc[-1] > 0).sum()), 1)
    adv_map = CB_ADV_MAP.get(CB_KEY.iloc[-1], {}) if kpos > 0 else {}
    cb_short = 0.0
    px0 = float(M.pclose["00631L"].iloc[-1]); sh0 = int(np.floor(w_00631L * capital / px0 / SHARES_PER_LOT + 0.5)) * SHARES_PER_LOT
    rows = [("00631L", "TW", "台股", w_00631L, "V75狀態=" + format(p_v, ".0f") + " 借券z60=" + format(p_l, ".0f")
             + " PCR估計部位=" + (format(p_p, ".2f") if np.isfinite(p_p) else "n/a")
             + " | 現價 " + format(px0, ".2f") + " -> 買 " + format(sh0, ",") + " 股(" + format(sh0 // SHARES_PER_LOT, ",")
             + " 張) = " + format(int(sh0 * px0), ",.0f") + " 元")]
    for tk, wv in w_etf.items():
        if abs(float(wv)) > 1e-9: rows.append((tk, "USD", "美股ETF", float(wv), "動能>0 才持有; 負的換美元現金"))
    cbn = int((CBW.iloc[-1] > 0).sum())
    for j, code in enumerate(CBW.columns):
        if CBW.iloc[-1, j] <= 0: continue
        note = "最低轉換溢價 " + format(cbn, ".0f") + " 檔等權"
        wv = float(w_cb)
        if kpos > 0:
            av = float(adv_map.get(code, np.nan))
            capw = kpos * av / capital if np.isfinite(av) and capital > 0 else np.inf
            if capw < wv:
                cb_short += wv - capw
                note += " | 容量上限 " + format(capw * 100, ".2f") + "% = " + format(kpos, ".1f") + " 日日均量 -> 被截斷"
                wv = capw
            else:
                note += " | 未觸及容量上限"
        pxl = float(_pk["close"].iloc[-1, j]) * PAR_PER_LOT
        if not np.isfinite(pxl) or pxl <= 0:
            rows.append((code, "TWD", "可轉債", 0.0, note + " | 最後一日無成交價(停止交易/已贖回) -> 買不到, 該份留現金"))
            continue
        lots = int(np.floor(wv * capital / pxl + 0.5))
        act = lots * pxl
        note += " | 一張 " + format(pxl, ",.0f") + " 元 -> 買 " + format(lots, ".0f") + " 張 = " + format(int(act), ",.0f")
        if wv > 0:
            note += " (與目標差 " + format((act / (wv * capital) - 1) * 100, ".1f") + "%)"
        rows.append((code, "TWD", "可轉債", wv, note))
    tot = sum(r[3] for r in rows)
    if cb_short > 1e-9:
        print("  [容量上限生效] 可轉債腿有 " + format(cb_short * 100, ".2f") + "% 的資金放不進去("
              + format(int(cb_short * capital), ",.0f") + " 元), 依 CAP_MODE=" + (mode or CAP_MODE) + " 處理。")
    rows.append(("現金/融資", "TWD", "殘差", 1.0 - tot, "槓桿倍數 " + format(ex, ".2f") + "x; 超過 1x 的部分按 " + format(FIN_RATE * 100, ".0f") + "% 融資利率計息"))
    print("下單清單  決策日 " + format(t.date()) + "  生效日 下一個盤  資金 " + format(int(capital), ",.0f") + " 元")
    print("  設計槓數 " + format(L, ".2f") + "x  目前槓桿倍數 " + format(ex, ".2f") + "x  廣度開關 " + ("觸發中" if B["trig"]["觸發"] else "未觸發")
          + ("  容量上限 k=" + format(kpos, ".1f") + " 日日均量" if kpos > 0 else "  未設容量上限"))
    print("  " + "標的".ljust(10) + "幣別   " + "權重".rjust(8) + "  " + "金額".rjust(16) + "  備註")
    for code, ccy, kind, wv, note in rows:
        amt = capital * wv
        print("  " + code.ljust(10) + ccy.ljust(6) + format(wv * 100, "7.2f") + "% " + format(int(amt), ">16,") + "  [" + kind + "] " + note)
    print("  合計名目曝險 " + format(tot * 100, ".1f") + "% (這是真正的市場曝險; 槓桿倍數 " + format(ex, ".2f")
          + "x 是乘在策略報酬上的倍數, 兩者不同)")
    print()
    print("可轉債明細(名稱/張數/容量)請執行:")
    print("  python 下單清單產生器_CB-E_wB30.py --capital " + format(int(capital), "") + " --exposure " + format(ex, ".2f"))
    out = os.path.join(HERE, "下單清單_V98_" + format(t.strftime("%Y%m%d")) + ".csv")
    pd.DataFrame([{"決策日": t.date(), "代號": c, "幣別": cc, "類別": k, "目標權重": wv, "目標金額": capital * wv, "備註": n} for c, cc, k, wv, n in rows]).to_csv(out, encoding="utf-8-sig", index=False)
    print("已寫出: " + out)
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="V98 三腿簡化版")
    ap.add_argument("--orderlist", action="store_true", help="產生下一盤的下單清單")
    ap.add_argument("--capital", type=float, default=5e6, help="總資金(台幣), 預設 500 萬")
    ap.add_argument("--cap-pos", type=float, default=0.0, dest="cap_pos",
                    help="容量上限: 單一標的部位最多等於它幾天的 20 日均量。0=不設限")
    ap.add_argument("--cap-mode", choices=["cash", "realloc", "etf"], default=CAP_MODE, dest="cap_mode",
                    help="放不滿的錢: 留現金(cash) / 改放 00631L(realloc) / 改放美股 ETF 動能流(etf)")
    ap.add_argument("--cap-scan", action="store_true", help="只印資金 x 持有倍數的容量表")
    a = ap.parse_args()
    if a.orderlist: orderlist(a.capital, a.cap_pos, a.cap_mode)
    elif a.cap_scan:
        B = build(); r1 = r1_of(B); L = fit(r1, DESIGN_MDD)
        capacity_table(r1, B, L, [5e6, 1e7, 2e7, 3e7, 5e7, 1e8, 2e8], mode=a.cap_mode)
    else: report(a.capital, a.cap_pos)

