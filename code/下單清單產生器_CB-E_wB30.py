# -*- coding: utf-8 -*-
"""下單清單產生器 —— V95 58) 的 CB-E wB=30% 配置（可轉債腿）

來源: straget_0050_正二_V95_隔夜疊加版.py 的 __main__ 58) 段。
本檔把那段回測的「選債 + 曝險」邏輯原封不動搬下來, 輸出成可以照著下單的清單。

選債與曝險一律只讀 v87_cache 的快取(cb_pack.pkl / bl56.pkl), 不重新抓 finlab,
所以第 0) 節的一致性檢查應該要精確重現 58) 乙表的 137.2% / -19.9% / Sharpe 2.67 / 7.80x。
只有「債券簡稱、發行餘額、賣回權、終止日」這類顯示用欄位會去抓 finlab;
抓不到就只顯示代號, 不影響任何數字。

用法:
    python 下單清單產生器_CB-E_wB30.py
    python 下單清單產生器_CB-E_wB30.py --capital 200000000
    python 下單清單產生器_CB-E_wB30.py --asof 2026-11-30 --hist 12 --csv 下單.csv
    python 下單清單產生器_CB-E_wB30.py --no-names        # 不連 finlab(有本地快取就用快取)

輸出六段: 0) 與 58) 的一致性檢查、1) 該交易的這一批(含權重/金額/張數/流動性)、2) 新舊批次差額單、
3) 歷次入池/出池、4) 總曝險算法與對照表、5) 上線前要確認的事。
注意: 第 1) 節的容量 (a) 與第 5) 節的幾個數字是 58) 的原文引用, 改上面的常數不會跟著變。
"""
import argparse
import os
import sys
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "v87_cache")
PACK = os.path.join(CACHE, "cb_pack.pkl")
BL56 = os.path.join(CACHE, "bl56.pkl")
INFO_CACHE = os.path.join(CACHE, "cb_info_recent.pkl")
FINLAB_TOKEN = "Vww04G2yj5qcHkqX6yNCKIOw/GE2oJ9dIlFftXoeN3NqjQTv0YAqWujox5k/ilKd#vip_m"

# --- 與 58) 完全一致的參數。改這裡等於改策略, 不要下單時臨時動。 ---
START = "2015-01-01"
TRAIN_END = "2021-01-01"      # 槓數只用這段擬合
W_B = 0.30                    # 可轉債腿在合夥裡的權重
LIQ_MIN = 5e6                 # CB-E 口徑: 20 日均成交金額 >= 5 百萬元
NB_MIN = 10                   # 5 日均成交筆數 >= 10
TOP_N = 10                    # 選最低轉換溢價 10 檔, 等權
LAG = 2                       # 訊號延遲 2 個交易日(報表盤後公布)
FEE_A = 5e-4                  # A 腿 5bp/邊(期貨級)
FEE_B = 10e-4                 # B 腿 10bp/邊
TARGET_MDD = 0.20             # 設計回撤預算
FIN_RATE = 0.03               # 超過 1 倍槓桿部分的融資年利率
CASH_RATE = 0.02              # 未投資部分的現金利率
DD_TRIGGER = 0.06             # 回撤每 6% 減 1 倍曝險
MIN_EXPOSURE_RATIO = 0.15     # 曝險下限 = 0.15 x 槓數
PAR_PER_LOT = 1000.0          # 一張的價值 = 收盤價 x 1000(每張面額 10 萬元)
PARTICIPATION_CAP = 0.05      # 單一標的占其日均成交金額的上限

# 58) 乙表的權威數字, 用來驗證這個產生器沒有跑偏
EXPECT = {"cagr": 1.372, "mdd": -0.199, "sharpe": 2.67, "lev": 7.80}


def rebal_flags(ci):
    """每個 ISO 週最後一個交易日 = 調倉日(與 58) 的 _mkrebal57 相同)"""
    bs = np.zeros(len(ci), dtype=bool)
    iso = ci.isocalendar()
    gs = pd.Series(ci, index=ci).groupby([iso.year, iso.week]).tail(1)
    bs[ci.get_indexer(gs.values)] = True
    return bs


def build_schedule(pack):
    """選債排程。回傳 W(每日實際適用權重)、g(未計費日報酬)、td(日均換手)、ad(持股合計日均量)、
    hist(每次調倉的決策日與選到的代號)、dpos(每一列權重是哪一天決定的)。"""
    ok, prem, close, liq, nb = pack["ok"], pack["prem"], pack["close"], pack["liq"], pack["nb"]
    ci, cs = close.index, list(close.columns)
    crt = close.pct_change().fillna(0.0)
    elig = ok & (liq >= LIQ_MIN) & (nb.rolling(5, min_periods=3).mean() >= NB_MIN)
    br = rebal_flags(ci)
    ev, sv, rv, lv = elig.values, prem.values, crt.values, liq.values
    ns = len(cs)
    raw = np.zeros((len(ci), ns))
    tn = np.zeros(len(ci))
    badv = np.full(len(ci), np.nan)
    dpos = np.full(len(ci), -1)
    hist = []
    cu = np.zeros(ns)
    dp = -1
    for i in range(len(ci)):
        if br[i]:
            mv = ev[i] & np.isfinite(sv[i])
            od = [k for k in np.argsort(np.where(mv, sv[i], np.inf))[:TOP_N] if mv[k]]
            t2 = np.zeros(ns)
            if od:
                t2[od] = 1.0 / len(od)
            tn[i] = np.abs(t2 - cu).sum()
            cu = t2
            dp = i
            if od:
                badv[i] = float(np.nansum(lv[i][od]))
            hist.append((ci[i], [cs[k] for k in od], np.array([sv[i][k] for k in od], dtype=float)))
        raw[i] = cu
        dpos[i] = dp
    w = pd.DataFrame(raw, index=ci, columns=cs).shift(LAG)
    g = pd.Series((raw * rv).sum(axis=1), index=ci).shift(LAG).fillna(0.0)
    g = g[g.index >= pd.Timestamp(START)]
    td = float(pd.Series(tn, index=ci).shift(LAG).fillna(0.0).mean())
    ad = float(np.nanmean(badv[badv > 0])) if (badv > 0).any() else float("nan")
    return w, g, td, ad, hist, pd.DataFrame(dpos, index=ci, columns=["d"]), ci, cs


def perf(r, start):
    r = r[r.index >= start]
    eq = (1 + r).cumprod()
    yrs = (r.index[-1] - r.index[0]).days / 365.25
    return eq.iloc[-1] ** (1 / yrs) - 1, (eq / eq.cummax() - 1).min(), r.mean() / r.std() * np.sqrt(252)


def sim(r, td, lev):
    """與 58) 的 _sim57 逐字相同(含 dd_fade 去風險、融資成本、兩腿成本)。另回傳曝險路徑。"""
    rv = r.values.astype(float)
    out = np.empty(len(rv))
    exs = np.empty(len(rv))
    eq = 1.0
    pk = 1.0
    ww = 1.0
    pe = 1.0
    for i in range(len(rv)):
        ex = lev * ww
        exs[i] = ex
        nt = (rv[i] * ex
              - max(ex - 1.0, 0.0) * FIN_RATE / 252.0 + max(1.0 - ex, 0.0) * CASH_RATE / 252.0
              - abs(ex - pe) * (1.0 - W_B) * FEE_A
              - ex * W_B * td * FEE_B)
        out[i] = nt
        eq *= (1.0 + nt)
        pk = max(pk, eq)
        ww = max(MIN_EXPOSURE_RATIO, 1.0 + (eq / pk - 1.0) / DD_TRIGGER)
        pe = ex
    return pd.Series(out, index=r.index), pd.Series(exs, index=r.index)


def fit_lev(r, td):
    """槓數只用 2015-2020 擬合: 找最大的 L 讓那段回撤不超過 -20%。"""
    lev = 0.8
    for cand in np.arange(0.8, 30.05, 0.2):
        rr, _ = sim(r, td, float(cand))
        if perf(rr[rr.index < pd.Timestamp(TRAIN_END)], START)[1] >= -TARGET_MDD:
            lev = float(cand)
        else:
            break
    return lev


def load_info(since, want_names):
    """顯示用的靜態欄位。優先讀快取; 沒有才抓 finlab。抓失敗回傳 None(只顯示代號)。"""
    fields = ["symbol", "date", "債券簡稱", "上月底發行餘額", "轉換迄日", "終止櫃檯買賣日",
              "最近賣回權起日", "最近賣回權迄日", "最近賣回權價格", "stock_id"]
    if os.path.exists(INFO_CACHE):
        try:
            cached = pd.read_pickle(INFO_CACHE)
            if cached["date"].min() <= since:
                return cached
        except Exception:
            pass
    if not want_names:
        return None
    try:
        import finlab
        finlab.login(FINLAB_TOKEN)
        from finlab import data as fd
        raw = pd.DataFrame(fd.get("cb_published_info"))[fields]
        raw["date"] = pd.to_datetime(raw["date"])
        raw = raw[raw["date"] >= since]
        os.makedirs(CACHE, exist_ok=True)
        raw.to_pickle(INFO_CACHE)
        return raw
    except Exception as e:
        print("  [注意] 抓不到債券簡稱/餘額 (%r) -> 只顯示代號, 不影響任何數字" % (repr(e)[:80],))
        return None


def info_lookup(inf):
    if inf is None:
        return {}
    out = {}
    for sym, gdf in inf.sort_values("date").groupby("symbol"):
        last = gdf.iloc[-1]
        out[str(sym)] = {
            "name": str(last["債券簡稱"]),
            "bal": float(last["上月底發行餘額"]) if pd.notna(last["上月底發行餘額"]) else float("nan"),
            "cv_end": last["轉換迄日"],
            "delist": last["終止櫃檯買賣日"],
            "put_end": last["最近賣回權迄日"],
            "put_px": float(last["最近賣回權價格"]) if pd.notna(last["最近賣回權價格"]) else float("nan"),
        }
    return out


def main():
    ap = argparse.ArgumentParser(description="V95 58) CB-E wB=30% 的下單清單產生器")
    ap.add_argument("--capital", type=float, default=5e7, help="總資金(台幣), 預設 5,000 萬")
    ap.add_argument("--asof", default=None, help="以哪一天為準(預設 = 面板之後的下一個盤, 也就是你現在要交易的這一批)")
    ap.add_argument("--hist", type=int, default=8, help="顯示最近幾次調倉的入池/出池, 預設 8")
    ap.add_argument("--csv", default=None, help="把清單匯出到這個 CSV 路徑")
    ap.add_argument("--exposure", type=float, default=None, help="覆蓋總曝險倍數(預設用回測路徑最後一天)")
    ap.add_argument("--no-names", action="store_true", help="不連 finlab; 有本地快取 cb_info_recent.pkl 就用快取")
    a = ap.parse_args()

    for pth in (PACK, BL56):
        if not os.path.exists(pth):
            print("找不到 %s" % pth)
            print("請先跑一次 straget_0050_正二_V95_隔夜疊加版.py 產生快取。")
            return 1

    pack = pd.read_pickle(PACK)
    bl = pd.read_pickle(BL56)
    w, g, td, ad, hist, dpos, ci, cs = build_schedule(pack)
    gi = g.reindex(bl.index).fillna(0.0)
    r = (1.0 - W_B) * bl + W_B * gi
    n = len(ci)
    hist_pos = {int(ci.get_indexer([d])[0]): (d, cds, pvs) for d, cds, pvs in hist}
    reb_pos = sorted(hist_pos)

    print("=" * 104)
    print("下單清單產生器 —— V95 58) 的 CB-E wB=30%% (可轉債腿)   資金 %s 元" % format(int(a.capital), ","))
    print("=" * 104)
    print("  入池條件: 20 日均成交金額 >= %s 萬 且 5 日均成交筆數 >= %d" % (format(int(LIQ_MIN / 1e4), ","), NB_MIN))
    print("  組合規則: 選最低轉換溢價 %d 檔等權、每週最後交易日調倉、訊號延遲 %d 個交易日" % (TOP_N, LAG))
    print("  成本假設: A 腿 %.0fbp/邊、B 腿 %.0fbp/邊; 設計回撤 -%.0f%%; 融資 %.1f%%、現金 %.1f%%"
          % (FEE_A * 1e4, FEE_B * 1e4, TARGET_MDD * 100, FIN_RATE * 100, CASH_RATE * 100))

    lev = fit_lev(r, td)
    rr, ex = sim(r, td, lev)
    c, d, s = perf(rr, START)
    co, do, so = perf(rr, "2021-01-01")
    print()
    print("=== 0) 一致性檢查（這個產生器必須重現 58) 乙表的同一格）===")
    print("  本產生器: 槓數 %.2fx 全期 CAGR %.1f%% MDD %.1f%% Sharpe %.2f | OOS2021+ CAGR %.1f%% MDD %.1f%% Sharpe %.2f"
          % (lev, c * 100, d * 100, s, co * 100, do * 100, so))
    print("  58) 權威: 槓數 %.2fx 全期 CAGR %.1f%% MDD %.1f%% Sharpe %.2f"
          % (EXPECT["lev"], EXPECT["cagr"] * 100, EXPECT["mdd"] * 100, EXPECT["sharpe"]))
    bad = []
    if abs(lev - EXPECT["lev"]) > 0.21:
        bad.append("槓數")
    if abs(c - EXPECT["cagr"]) > 0.01:
        bad.append("CAGR")
    if abs(d - EXPECT["mdd"]) > 0.006:
        bad.append("MDD")
    if abs(s - EXPECT["sharpe"]) > 0.03:
        bad.append("Sharpe")
    print("  判定: %s" % ("通過, 這個產生器與 58) 是同一套邏輯" if not bad else "不一致 -> " + "/".join(bad) + " -> 請以主腳本為準"))

    # ---- 決定「你要交易的這一批」是哪一次調倉 ----
    if a.asof:
        tsel = ci[ci <= pd.Timestamp(a.asof)]
        if len(tsel) == 0:
            print("asof 太早, 面板從 %s 開始" % ci.min().date())
            return 1
        ti = int(ci.get_loc(tsel[-1]))
        target = "%s 這一天適用的持股" % tsel[-1].date()
    else:
        ti = n
        target = "面板之後的下一個盤(你現在要交易的)"
    cand = [rp for rp in reb_pos if rp + LAG <= ti]
    if not cand:
        print("這個日期之前還沒有任何調倉, 沒有持股可給。")
        return 1
    di = cand[-1]
    prev_di = cand[-2] if len(cand) >= 2 else None
    dec_day, codes, pvs = hist_pos[di]
    if di == n - 1:
        print("  [注意] 面板最後一天被當成週尾, 它不算是真正的調倉日。請用 --asof 指定一個日期, 或等主腳本更新面板。")
    eff_pos = di + LAG
    eff_day = str(ci[eff_pos].date()) if eff_pos < n else "面板後的下一個盤"
    tref = ci[-1]
    prev_dec, prev_codes = (str(hist_pos[prev_di][0].date()), hist_pos[prev_di][1]) if prev_di is not None else ("(無)", [])

    cl, pr, lq = pack["close"], pack["prem"], pack["liq"]
    ex_now = a.exposure if a.exposure is not None else float(ex.iloc[-1])
    ex_date = ex.index[-1]
    cb_budget = a.capital * ex_now * W_B
    lk = info_lookup(load_info(dec_day - pd.Timedelta(days=200), not a.no_names))
    reb_turn = min(1.0, td * 5.0)

    print()
    print("=== 1) 你要交易的這一批 ===")
    print("  目標: %s" % target)
    print("  訊號決策日 %s 收盤 -> %s 開始生效。上一批的決策日是 %s。" % (dec_day.date(), eff_day, prev_dec))
    print("  價格與量能參考日 %s（面板最後一天）。張數 = 金額 / (收盤價 x 1000), 每張面額 10 萬元。" % tref.date())
    print("  總曝險 %.2fx%s, CB 腿占 %.0f%% -> CB 腿預算 %s 元"
          % (ex_now, "" if a.exposure is not None else "（取自回測路徑最後一天 %s, 詳見第 4) 節）" % ex_date.date(),
             W_B * 100, format(int(cb_budget), ",")))
    if len(codes) < TOP_N:
        print("  [警告] 可選池只有 %d 檔、不到 %d 檔 -> 每檔權重被動提高到 %.0f%%, 集中度比回測假設高"
              % (len(codes), TOP_N, 100.0 / max(len(codes), 1)))
    print()
    print("  日均換手 %.1f%% -> 每次調倉換手約 %.0f%%（下面兩個流動性欄位用這個口徑）" % (td * 100, reb_turn * 100))
    print()
    print("  排名 | 代號  | 名稱     | 收盤價 | 轉換溢價 | 轉換價值 | 權重  | 目標金額    | 張數 | 日均成交(萬) | 部位/日均量 | 調倉日參與率 | 餘額(萬) | 距終止日")
    wt = 1.0 / max(len(codes), 1)
    rows = []
    caps = []
    order = sorted(range(len(codes)), key=lambda j: float(pvs[j]))
    for rank, j in enumerate(order, 1):
        k = codes[j]
        px = float(cl.loc[tref, k])
        pv = float(pvs[j])
        tv = px / (1.0 + pv)
        amt = cb_budget * wt
        lots = int(round(amt / (px * PAR_PER_LOT))) if px > 0 else 0
        adv = float(lq.loc[tref, k])
        liquid = (adv > 0) and (adv == adv)
        dtc = amt / adv if liquid else float("nan")
        part = dtc * reb_turn if liquid else float("nan")
        if liquid:
            caps.append((PARTICIPATION_CAP * adv / max(reb_turn, 1e-9)) / wt)
        meta = lk.get(str(k), {})
        nm = meta.get("name", "-")
        bal = meta.get("bal", float("nan"))
        dl = meta.get("delist")
        dleft = (pd.Timestamp(dl) - tref).days if pd.notna(dl) else None
        print("  %4d | %-5s | %-8s | %6.2f | %7.1f%% | %8.2f | %4.1f%% | %11s | %5s | %11s | %9s | %10s | %9s | %s"
              % (rank, k, nm[:8], px, pv * 100, tv, wt * 100, format(int(amt), ","), format(lots, ","),
                 format(int(adv / 1e4), ",") if liquid else "-",
                 ("%.2f 天" % dtc) if liquid else "-",
                 ("%.1f%%" % (part * 100)) if liquid else "-",
                 format(int(bal / 1e4), ",") if pd.notna(bal) else "-",
                 ("%d 天" % dleft) if dleft is not None else "-"))
        rows.append({"生效日": eff_day, "決策日": str(dec_day.date()), "排名": rank, "代號": k, "名稱": nm,
                     "收盤價": px, "轉換溢價": pv, "轉換價值": tv, "權重": wt, "目標金額": amt, "張數": lots,
                     "日均成交金額": adv, "部位對日均量天數": dtc, "調倉日參與率": part,
                     "上月底發行餘額": bal, "終止櫃檯買賣日": dl,
                     "最近賣回權迄日": meta.get("put_end"), "最近賣回權價格": meta.get("put_px"),
                     "總曝險": ex_now, "槓數": lev, "CB腿權重": W_B, "資金": a.capital})
        if not liquid:
            print("       ^ [警告] 這檔在 %s 沒有可算的日均成交金額(停牌或量能中斷)。回測對它的報酬是把價格沿用前一日,"
                  % tref.date())
            print("         也就是 57) 講的「薄市場價格更新慢」, 10bp 的成本假設對它沒有意義。")
        elif part > PARTICIPATION_CAP:
            print("       ^ [警告] 調倉日參與率 %.1f%% 超過 %.0f%% 假設, 這一檔的滑點會比回測的 %.0fbp 差"
                  % (part * 100, PARTICIPATION_CAP * 100, FEE_B * 1e4))
        if pd.notna(bal) and amt > 0.01 * bal:
            print("       ^ [警告] 目標金額超過發行餘額的 1%, 建倉會自己把價格拉上去")
        if dleft is not None and dleft < 60:
            print("       ^ [注意] %d 天後終止櫃檯買賣, 下次調倉就會自動出場" % dleft)

    print()
    print("  容量: 三個數字, 差非常遠。綁住你的是名目金額, 不是總資金, 所以一定要先除以曝險。")
    print("    (a) 58) 的總量口徑: 整個 CB 腿合計日均量 x 5% 參與率 -> CB 腿名目 69 百萬元。")
    print("        58) 把它除以 wB 得到「組合 230 百萬元」, 那等於假設曝險 E=1。這個策略實際跑 %.2fx," % lev)
    print("        同一個名目容量換算成總資金要再除以 %.2f -> 總量口徑的真實上限約 %s 元。"
          % (lev, format(int(69e6 / (lev * W_B)), ",")))
    if caps:
        cap_cb = min(caps)
        print("    (b) 逐檔口徑(嚴格, 綁最緊): 等權把同樣的錢放進深淺差 15 倍的池子, 最薄那一檔先綁住。")
        print("        以這 %d 檔, 要讓每一檔的調倉日參與率都 <=5%% -> CB 腿名目上限 %s 元。"
              % (len(codes), format(int(cap_cb), ",")))
        print("        換算成總資金: 滿槓 E=%.2fx 時 %s 元; 以目前 E=%.2fx 時 %s 元。"
              % (lev, format(int(cap_cb / (lev * W_B)), ","), ex_now, format(int(cap_cb / (ex_now * W_B)), ",")))
        print("        超過 (b) 不是不能做, 而是要嘛接受薄的那幾檔滑點超過 %.0fbp, 要嘛改成按流動性加權" % (FEE_B * 1e4))
        print("        (那會改變策略本身, 必須回主腳本重跑回測, 不能用這個產生器直接換)。")
    print("    (c) 實地驗證: 先按 (b) 的金額跑 6 個月, 把每一檔的實際滑點記下來。這是唯一能把 10bp 假設")
    print("        換成證據的動作, 也是 58) 自己建議的落地順序。")

    if a.csv:
        pd.DataFrame(rows).to_csv(a.csv, index=False, encoding="utf-8-sig")
        print()
        print("  已匯出 %s" % a.csv)

    print()
    print("=== 2) 從上一批換到這一批, 要下的單 ===")
    cur_set = set(codes)
    prv_set = set(prev_codes)
    adds = sorted(cur_set - prv_set)
    rems = sorted(prv_set - cur_set)
    keeps = sorted(cur_set & prv_set)
    prev_wt = 1.0 / max(len(prev_codes), 1)
    if not prev_codes:
        print("  這是第一次調倉, 全部是新建倉。")
    print("  賣出 %d 檔（每檔約 %s 元, 以兩批曝險相同估算）:" % (len(rems), format(int(cb_budget * prev_wt), ",")))
    for k in rems:
        px = float(cl.loc[tref, k])
        print("    %s %-8s 收盤 %6.2f -> 賣 %s 張"
              % (k, lk.get(str(k), {}).get("name", "")[:8], px,
                 format(int(round(cb_budget * prev_wt / (px * PAR_PER_LOT))), ",")))
    print("  買進 %d 檔（每檔 %s 元）:" % (len(adds), format(int(cb_budget * wt), ",")))
    for k in adds:
        px = float(cl.loc[tref, k])
        print("    %s %-8s 收盤 %6.2f -> 買 %s 張"
              % (k, lk.get(str(k), {}).get("name", "")[:8], px,
                 format(int(round(cb_budget * wt / (px * PAR_PER_LOT))), ",")))
    print("  維持 %d 檔（不需要動）: %s" % (len(keeps), ", ".join(keeps) or "無"))
    print("  註: 上一批與這一批的權重都是等權, 若兩批的檔數不同, 維持的那幾檔也要按比例增減部位。")

    print()
    print("=== 3) 最近 %d 次調倉的入池/出池 ===" % a.hist)
    hs = hist[-a.hist:]
    for j in range(len(hs) - 1, -1, -1):
        dd, cds, _pvs = hs[j]
        ip = int(ci.searchsorted(dd, side="left"))
        eff = str(ci[ip + LAG].date()) if ip + LAG < n else "面板後的下一個盤"
        cur = set(cds)
        prv = set(hs[j - 1][1]) if j > 0 else set()
        note = ""
        if dd == ci[-1]:
            note = "   <- 面板最後一天被当成週尾, 實際上下個週五才是調倉日; 這次調倉不影響任何回測數字"
        print("  決策日 %s -> 生效 %s | 進 %s | 出 %s%s"
              % (dd.date(), eff,
                 ", ".join("%s%s" % (x, lk.get(str(x), {}).get("name", "")) for x in sorted(cur - prv)) or "無",
                 ", ".join("%s%s" % (x, lk.get(str(x), {}).get("name", "")) for x in sorted(prv - cur)) or "無",
                 note))

    floor_dd = -(1.0 - MIN_EXPOSURE_RATIO) * DD_TRIGGER
    print()
    print("=== 4) 總曝險怎麼算（報酬主要來自這裡, 不是選債）=== ")
    print("  曝險 E = %.2fx 乘上一個回撤因子: E = %.2f x max(%.2f, 1 + 組合回撤 / %.2f)"
          % (lev, lev, MIN_EXPOSURE_RATIO, DD_TRIGGER))
    print("  組合回撤每加深 %.0f%%, 曝險減掉一倍; 回撤超過 %.1f%% 之後都貼在地板 %.2fx。"
          % (DD_TRIGGER * 100, floor_dd * 100, MIN_EXPOSURE_RATIO * lev))
    print("  這是 58) 裡既有的 dd_fade 機制, 不是我新加的。")
    print()
    print("  組合回撤 -> 曝險 -> CB 腿金額（資金 %s 元）" % format(int(a.capital), ","))
    for ddv in (0.0, -0.01, -0.02, -0.03, -0.04, -0.051, -0.10, -0.30):
        ww = max(MIN_EXPOSURE_RATIO, 1.0 + ddv / DD_TRIGGER)
        ev = lev * ww
        print("    %6.1f%% | %5.2fx | %14s 元" % (ddv * 100, ev, format(int(a.capital * ev * W_B), ",")))
    print()
    print("  回測路徑最後 10 天的實際曝險:")
    for dt, ev in ex.tail(10).items():
        print("    %s | %.2fx" % (dt.date(), ev))
    print()
    print("  [重要] A 腿(bl56)的訊號只到 %s, 所以上面的 E 是那一天算出來的。" % ex_date.date())
    print("         要今天的 E: 先重跑主腳本刷新 v87_cache/bl56.pkl; 或是你知道目前組合回撤就用上面那張對照表,")
    print("         或直接 --exposure <倍數> 覆蓋。第 1) 節的選債清單不受這件事影響(它只需要可轉債面板)。")

    print()
    print("=== 5) 上線前請先確認這五件事 ===")
    print("  1) 這是回測。58) 的打折測試(可轉債那層報酬打七折仍有 107.6%/-20.0%)是我能給的最強保護, 不是保證。")
    print("  2) 容量以第 1) 節的 (b) 為準。58) 講的 230 百萬元是總量口徑且假設 E=1, 兩個地方都偏樂觀。")
    print("  3) 可轉債不是避險: 2018/2022 兩年加了它反而更差(-10.2% vs -12.4%、-4.7% vs -2.4%)。")
    print("  4) 建議先用 CB-D 口徑(日均成交 1,000 萬)跑 6 個月記錄實際滑點; 滑點 <=15bp 再降到這個 500 萬口徑。")
    print("  5) 賣回權/強制贖回的結算價不在價格序列裡, 到期前最後一段報酬沒算進去(這讓回測偏保守)。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
