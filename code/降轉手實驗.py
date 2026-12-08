# -*- coding: utf-8 -*-
r"""
降轉手實驗.py  (2026-12-08)
================================
可轉債腿的「調倉頻率 x 轉換溢價排名緩衝帶」該怎麼選。RESEARCH.md §12 的對應腳本。

動機: §11 發現成本(不是容量牆)才是主要拖累, 而成本由轉手率主導(週頻日轉手 13.47%)。
      最直接的一刀就是降轉手。這輪把它量化, 並回答「我 500 萬到底該不該降」。

四個輸出
  1) 毛績效(不收任何成本): 轉換溢價的 alpha 衰得多快 -> 降頻就是直接砍報酬
  2) 複利帳戶口徑: 帳戶跟著複利成長(回測原始口徑), 各變體 x 衝擊常數 c 的淨績效
  3) 固定帳戶口徑: 維持帳戶規模固定(獲利定期取出), 各「資金規模 x 變體」的淨績效
     <- 這張才是可執行的一張: 它直接告訴你「多少資金以上該改用哪一種頻率」
  4) 參與率實測: 把上面的門檻換成每天可檢查的指標(單檔換手金額 / 該檔日均量)

兩個方法論要求(前一版做錯, 這裡是修正版)
  * 每個(變體, c, 資金規模)都要**重新擬合槓數**(同一條規則: 2015-2020 模擬回撤 <= -15%)。
    共用同一個槓數會系統性高估低轉手變體。
  * 成本對比要用 c=0 減 c=1(兩者都收 10bp 費率)。用「毛報酬 - 淨報酬」會把費率也算進
    「衝擊成本」裡, 那是上一版那個 115pp 的來源, 不要引用。

成本模型(與 §11 同一個)
  單筆成交 Q_i = |w_i,new - w_i,old| x 曝險 x 帳戶
  參與率 rho_i = min(Q_i / ADV_i, 1);  單邊成本 = Q_i x ( sigma_i(60日) x sqrt(rho_i) x c + 10bp )
  c=1 是平方根法則的常用常數, 這是**假設**, 所以 c 掃 0 / 0.5 / 1 / 2。

用法
  python 降轉手實驗.py              # 四張表全跑(約 5-8 分鐘)
  python 降轉手實驗.py --only 3     # 只跑第 3 張(資金規模決策表)
"""
import sys, os, time, argparse, importlib.util
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("--only", default="", help="只跑第幾張表(1/2/3/4), 空白=全部")
A = ap.parse_args()
t0 = time.time()
# 資料快取在開發目錄(V95 的 CACHE 是依它自己的位置推出来的), 所以這裡一律從開發目錄 import,
# 跟 容量階梯規則.py 一樣。repo 裡的這份是原始碼存檔, 要跑請在開發目錄跑。
HERE = "D:/AI專案/StockAgent/finlab/開發straget_0050_正二"
if not os.path.exists(os.path.join(HERE, "straget_0050_正二_V95_隔夜疊加版.py")):
    HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.join(HERE, "straget_0050_正二_V95_隔夜疊加版.py")
spec = importlib.util.spec_from_file_location("v95main", MAIN)
M = importlib.util.module_from_spec(spec); sys.modules["v95main"] = M
spec.loader.exec_module(M)
V98 = os.path.join(HERE, "straget_0050_正二_V98_三腿簡化版.py")
spec2 = importlib.util.spec_from_file_location("v98w", V98)
V = importlib.util.module_from_spec(spec2); sys.modules["v98w"] = V
spec2.loader.exec_module(V)
_pk = V._pk
ok, prm, clc, liq, nb = _pk["ok"], _pk["prem"], _pk["close"], _pk["liq"], _pk["nb"]
ci, cs = clc.index, list(clc.columns)
craw = clc.pct_change(); crtv = craw.fillna(0.0).values
elig = ok & (liq >= V.LIQ_MIN) & (nb.rolling(5, min_periods=3).mean() >= V.NB_MIN)
ev, sv, lv = elig.values, prm.values, liq.values
LAG, WB = V.LAG_CB, V.W_B
ser = pd.Series(ci, index=ci); iso = ci.isocalendar()
brW = np.zeros(len(ci), dtype=bool); brW[ci.get_indexer(ser.groupby([iso.year, iso.week]).tail(1).values)] = True
brM = np.zeros(len(ci), dtype=bool); brM[ci.get_indexer(ser.groupby([ci.year, ci.month]).tail(1).values)] = True
wks = np.where(brW)[0]
br2W = np.zeros(len(ci), dtype=bool); br2W[wks[::2]] = True
ever = np.zeros(len(cs), dtype=bool)
for i in wks:
    mv = ev[i] & np.isfinite(sv[i])
    od = np.argsort(np.where(mv, sv[i], np.inf))[:40]
    ever[od[mv[od]]] = True
KC = np.where(ever)[0]
svk, lvk, cvk, evk = sv[:, KC], lv[:, KC], crtv[:, KC], ev[:, KC]
Bx = V.build(); r1x = V.r1_of(Bx); idx = r1x.index
A_ = (Bx["A"] * Bx["mul"]).reindex(idx).fillna(0.0).values
n = len(idx)
sg = craw.rolling(60, min_periods=40).std().shift(1).reindex(idx).values.astype(float)[:, KC]
sg = np.where(np.isfinite(sg), sg, np.nanmedian(sg, axis=1)[:, None])
sig = np.clip(sg, 0.0005, 0.03)
START = V.START; CUT25 = V.CUT25
NPX = int(np.searchsorted(idx, V.TE, side="left"))


def build(N, reb, buf):
    br = {"W": brW, "2W": br2W, "M": brM}[reb]
    B = max(N, buf)
    gr = np.zeros(len(ci)); tn = np.zeros(len(ci)); cu = np.zeros(len(KC)); W = []
    aw = np.full((len(ci), len(KC)), np.nan); held = []
    for i in range(len(ci)):
        if br[i]:
            mv = evk[i] & np.isfinite(svk[i])
            order = [int(k) for k in np.argsort(np.where(mv, svk[i], np.inf)) if mv[k]]
            rk = {k: r for r, k in enumerate(order)}
            keep = [k for k in held if rk.get(k, 10 ** 9) < B][:N]
            ks = set(keep)
            sel = keep + [k for k in order if k not in ks][:N - len(keep)]
            t2 = np.zeros(len(KC))
            if sel:
                t2[sel] = 1.0 / len(sel); aw[i, sel] = lvk[i, sel]
            tn[i] = np.abs(t2 - cu).sum(); cu = t2; held = sel
        gr[i] = float((cu * cvk[i]).sum()); W.append(cu.copy())
    g = pd.Series(gr, index=ci).shift(LAG).fillna(0.0); g = g[g.index >= pd.Timestamp(START)]
    td = float(pd.Series(tn, index=ci).shift(LAG).fillna(0.0).mean())
    wm = pd.DataFrame(W, index=ci, columns=range(len(KC))).shift(LAG)
    ad = pd.DataFrame(aw, index=ci, columns=range(len(KC))).ffill().shift(LAG)
    return dict(gi=g.reindex(idx).fillna(0.0).values, td=td,
                Wm=wm.reindex(idx).ffill().fillna(0.0).values, Ad=ad.reindex(idx).ffill().values)


def run(L, P, acct, c_imp, nmax=n, cost=True, grow=True):
    """acct = 起始資金。grow=True: 部位與成本跟隨複利後的帳戶(回測原始口徑);
       grow=False: 以固定金額 acct 計算(獲利定期取出)。cost=False: 完全不收成本(看毛 alpha)。"""
    out = np.empty(nmax); eq = 1.0; pk = 1.0; w = 1.0; pex = 1.0
    up = np.zeros(len(KC)); adv_p = np.full(len(KC), np.nan)
    tgt0 = P["Wm"] * WB
    for i in range(nmax):
        ex = float(L) * w
        tgt = tgt0[i]; adv = P["Ad"][i]
        oka = np.isfinite(adv) & (adv > 0)
        wCB = float(tgt.sum()); gap = max(0.0, WB - wCB)
        adv_use = np.where(oka, adv, adv_p); oku = np.isfinite(adv_use) & (adv_use > 0)
        base = acct * eq if grow else acct
        dQ = np.abs(tgt - up) * ex * base
        rho = np.where(oku, np.minimum(dQ / np.where(oku, adv_use, 1.0), 1.0), 0.0)
        msk = (dQ > 0) & oku
        cc = 0.0 if not cost else float(np.nansum(
            dQ * (np.where(msk, sig[i] * np.sqrt(rho) * c_imp, 0.0) + np.where(msk, V.FEE_B, 0.0))))
        out[i] = (ex * ((1.0 - WB) * A_[i] + wCB * P["gi"][i] + gap * V.CASH_RATE / 252.0)
                  - max(ex - 1.0, 0.0) * V.FIN_RATE / 252.0 + max(1.0 - ex, 0.0) * V.CASH_RATE / 252.0
                  - (abs(ex - pex) * (1.0 - WB) * V.FEE_A if cost else 0.0)) - cc / base
        eq *= (1.0 + out[i]); pk = max(pk, eq); w = max(0.15, 1.0 + (eq / pk - 1.0) / 0.06); pex = ex
        up = tgt; adv_p = np.where(oku, adv_use, adv_p)
    return pd.Series(out, index=idx[:nmax])


def fit_L(P, c, acct, **kw):
    lo, hi = 0.8, 40.0
    for _ in range(11):
        mid = (lo + hi) / 2.0
        if V.perf(run(mid, P, acct, c, NPX, **kw), START)[1] >= -V.DESIGN_MDD:
            lo = mid
        else:
            hi = mid
    return float(int(lo / 0.2) * 0.2)


def cell(t):
    return format(t[0] * 100, "6.1f") + "(" + format(t[2], "2.2f") + ")"


SPECS = [("現行 週頻", "W", 10), ("週頻 緩衝20", "W", 20), ("週頻 緩衝50", "W", 50),
         ("半月頻 緩衝50", "2W", 50), ("月頻", "M", 10), ("月頻 緩衝20", "M", 20)]
SIZES = [5e6, 1e7, 2e7, 3e7, 5e7, 1e8, 2e8]
want = lambda k: (A.only == "") or (A.only == str(k))
PRE = {}
for _r, _b in {(r, b) for _, r, b in SPECS}:
    PRE[(_r, _b)] = build(10, _r, _b)
print("載入 " + format(time.time() - t0, ".0f") + "s   欄位空間 " + str(len(KC)) + " 檔   交易日 " + str(n)
      + "   設計槓桿 " + format(V.fit(r1x, V.DESIGN_MDD), ".2f") + "x(實際曝險中位 "
      + format(float(np.median(V.sim(r1x, V.fit(r1x, V.DESIGN_MDD), True)[1].values)), ".2f") + "x)")

if want(1):
    print()
    print("=== 1) 毛績效: 不收任何成本、無容量上限。看轉換溢價的 alpha 衰得多快 ===")
    print("  " + "變體".ljust(15) + "日轉手 平均持有 " + "全期 CAGR/Sharpe".rjust(20) + "到2025".rjust(18))
    for tag, reb, buf in SPECS:
        P = PRE[(reb, buf)]
        L = fit_L(P, 0.0, 5e6, cost=False)
        rr = run(L, P, 5e6, 0.0, cost=False)
        print("  " + tag.ljust(15) + format(P["td"] * 100, "5.2f") + "%" + format(2 / P["td"], "7.0f") + "天"
              + cell(V.perf(rr, START)).rjust(20) + cell(V.perf(rr[rr.index < CUT25], START)).rjust(18))

if want(2):
    print()
    print("=== 2) 複利帳戶口徑(回測原始: 帳戶跟著複利成長)。到 2025 年底 CAGR%(括號=Sharpe) ===")
    CS2 = [0.0, 0.5, 1.0, 2.0]
    print("  " + "變體".ljust(15) + "日轉手 " + "".join(("c=" + format(c, ".1f")).rjust(16) for c in CS2))
    for tag, reb, buf in SPECS:
        P = PRE[(reb, buf)]; cells = []
        for c in CS2:
            L = fit_L(P, c, 5e6)
            cells.append(cell(V.perf(run(L, P, 5e6, c)[lambda s: s.index < CUT25], START)).rjust(16))
        print("  " + tag.ljust(15) + format(P["td"] * 100, "5.2f") + "%" + "".join(cells))

if want(3):
    print()
    print("=== 3) 固定帳戶口徑(獲利定期取出, 不假設帳戶長到十億) <- 可執行的一張 ===")
    print("    到 2025 年底 CAGR%(括號=Sharpe); * = 該資金規模下最佳")
    for c in [0.5, 1.0, 2.0]:
        print()
        print("  衝擊常數 c = " + format(c, ".1f"))
        print("  " + "變體".ljust(15) + "日轉手 " + "".join((format(int(a / 1e4), ",") + "萬").rjust(17) for a in SIZES))
        rows = []; best = [-1.0] * len(SIZES); bi = [0] * len(SIZES)
        for tag, reb, buf in SPECS:
            P = PRE[(reb, buf)]; cells = []
            for j, acct in enumerate(SIZES):
                L = fit_L(P, c, acct, grow=False)
                t = V.perf(run(L, P, acct, c, grow=False)[lambda s: s.index < CUT25], START)
                if t[0] > best[j]:
                    best[j] = t[0]; bi[j] = len(rows)
                cells.append(cell(t).rjust(17))
            rows.append((tag, format(P["td"] * 100, "5.2f") + "%", cells))
        for i, (tag, tds, cells) in enumerate(rows):
            mk = ["*" if bi[j] == i else " " for j in range(len(SIZES))]
            print("  " + tag.ljust(15) + tds + "".join(c[:16] + m + c[16:] for c, m in zip(cells, mk)))
        print("  " + " ".join((format(int(a / 1e4), ",") + "萬->" + rows[bi[j]][0]).rjust(1) for j, a in enumerate(SIZES)))

if want(4):
    print()
    print("=== 4) 參與率實測: 換掉「一整檔部位」的金額 / 該檔日均量, 以及換算的衝擊成本 ===")
    print("    日波動中位 " + format(float(np.median(sig)) * 100, ".2f") + "%/日。用實際曝險路徑(中位 "
          + format(float(np.median(V.sim(r1x, V.fit(r1x, V.DESIGN_MDD), True)[1].values)), ".2f") + "x), 不是設計槓桿")
    for tag, reb, buf in [("現行 週頻", "W", 10), ("週頻 緩衝50", "W", 50)]:
        P = PRE[(reb, buf)]
        dW = np.abs(np.diff(P["Wm"] * WB, axis=0))
        adv = P["Ad"][1:]
        m = (dW > 0) & np.isfinite(adv) & (adv > 0)
        print("  " + tag)
        for acct in SIZES:
            rho = np.clip(np.where(m, dW * acct / np.where(m, adv, 1.0), np.nan)[m], 0, 1)
            print("    " + format(int(acct / 1e4), ">10,") + "萬  中位 " + format(np.median(rho) * 100, "6.2f")
                  + "%  90分位 " + format(np.percentile(rho, 90) * 100, "6.1f") + "%   衝擊 "
                  + format(float(np.median(sig)) * np.sqrt(np.median(rho)) * 1e4, "5.1f") + "bp x c   (固定成本 10bp)")
    print("    對照: 參與率 1% -> 衝擊約 10bp(等於券商費); 4% -> 20bp; 10% -> 30bp")
if want(5):
    print()
    print("=== 5) 各資金規模: 該用哪一種配置, 以及逐年績效 ===")
    print("    決策準則 = 最小最大遺憾: 對每個成本假設 c, 算「相對該 c 下最佳配置的差距」, 選那個差距最大的")
    print("    值最小的配置。這樣不需要先知道 c 也能決定。")
    print("    兩個版本: 甲 = c 取 0/0.5/1/2; 乙 = 把 c=0 拿掉。c=0 的意思是「成交完全不影響價格」, 一旦你的單")
    print("    要吃掉那檔日均量的 1% 以上(表 4: 500 萬就已經是 2.1%), 這個假設就不成立, 所以乙才是該用的。")
    CS5 = [0.0, 0.5, 1.0, 2.0]
    TAGS = [t for t, _, _ in SPECS]
    KEY = {t: (r, b) for t, r, b in SPECS}
    base0 = {}
    for t in TAGS:
        P0 = PRE[KEY[t]]
        L0 = fit_L(P0, 0.0, 5e6)
        base0[t] = V.perf(run(L0, P0, 5e6, 0.0)[lambda x: x.index < CUT25], START)[0]
    REC = {}; REG = {}; REC2 = {}; REG2 = {}
    for acct in SIZES:
        g = {}
        for t in TAGS:
            P5 = PRE[KEY[t]]
            row = [base0[t]]
            for c in CS5[1:]:
                L5 = fit_L(P5, c, acct, grow=False)
                row.append(V.perf(run(L5, P5, acct, c, grow=False)[lambda x: x.index < CUT25], START)[0])
            g[t] = row
        bestc = [max(g[t][j] for t in TAGS) for j in range(len(CS5))]
        REG[acct] = {t: max(bestc[j] - g[t][j] for j in range(len(CS5))) for t in TAGS}
        REC[acct] = min(TAGS, key=lambda t: REG[acct][t])
        b2 = [max(g[t][j + 1] for t in TAGS) for j in range(len(CS5) - 1)]
        REG2[acct] = {t: max(b2[j] - g[t][j + 1] for j in range(len(CS5) - 1)) for t in TAGS}
        REC2[acct] = min(TAGS, key=lambda t: REG2[acct][t])
    print()
    print("  建議與遺憾(到 2025 CAGR, pp)。遺憾越小越穩")
    print("  " + "資金規模".ljust(12) + "建議(乙)".ljust(16) + "遺憾".rjust(7) + "若連c=0也算".ljust(14) + "遺憾".rjust(7)
          + "現行週頻的遺憾".rjust(16) + "月頻的遺憾".rjust(12))
    for acct in SIZES:
        r = REC2[acct]
        print("  " + (format(int(acct / 1e4), ",") + "萬").ljust(12) + r.ljust(16)
              + format(REG2[acct][r] * 100, "7.1f") + REC[acct].ljust(14) + format(REG[acct][REC[acct]] * 100, "7.1f")
              + format(REG2[acct]["現行 週頻"] * 100, "16.1f") + format(REG2[acct]["月頻"] * 100, "12.1f"))
    print()
    print("  建議配置在 c=1.0(中央假設)下的完整績效。全期含 2026, 到 2025 才是可外推基準")
    print("  " + "資金規模".ljust(12) + "配置".ljust(16) + "日轉手 槓數 " + "全期 CAGR/MDD/Sh".rjust(22)
          + "到2025".rjust(22) + "OOS 2021+".rjust(22))
    STORE = {}
    for acct in SIZES:
        t = REC2[acct]; P5 = PRE[KEY[t]]
        L5 = fit_L(P5, 1.0, acct, grow=False)
        rr = run(L5, P5, acct, 1.0, grow=False)
        STORE[acct] = (t, rr)
        a = V.perf(rr, START); b = V.perf(rr[lambda x: x.index < CUT25], START); o = V.perf(rr, V.OOS)
        print("  " + (format(int(acct / 1e4), ",") + "萬").ljust(12) + t.ljust(16)
              + format(P5["td"] * 100, "6.2f") + "%" + format(L5, "5.1f")
              + (format(a[0] * 100, "7.1f") + "/" + format(a[1] * 100, "5.1f") + "/" + format(a[2], "4.2f")).rjust(22)
              + (format(b[0] * 100, "7.1f") + "/" + format(b[1] * 100, "5.1f") + "/" + format(b[2], "4.2f")).rjust(22)
              + (format(o[0] * 100, "7.1f") + "/" + format(o[1] * 100, "5.1f") + "/" + format(o[2], "4.2f")).rjust(22))
    print()
    y0 = int(idx[0].year); y1 = int(idx[-1].year)
    print("  逐年報酬% (各規模用上面建議的配置, c=1.0, 維持帳戶規模固定)")
    print("  註: 2026 是資料尾端的樣本內頭部數字, 對外的預期請以「到 2025」那一欄為準")
    print("  " + "年".ljust(6) + "".join((format(int(a / 1e4), ",") + "萬").rjust(13) for a in SIZES))
    for y in range(y0, y1 + 1):
        cells = []
        for acct in SIZES:
            a, _dd = V.yr(STORE[acct][1], y)
            cells.append((format(a * 100, ",.1f") if a == a else "nan").rjust(13))
        print("  " + str(y).ljust(6) + "".join(cells))
    print()
    print("  逐年最大回撤%")
    print("  " + "年".ljust(6) + "".join((format(int(a / 1e4), ",") + "萬").rjust(13) for a in SIZES))
    for y in range(y0, y1 + 1):
        cells = []
        for acct in SIZES:
            _a, dd = V.yr(STORE[acct][1], y)
            cells.append((format(dd * 100, ",.1f") if dd == dd else "nan").rjust(13))
        print("  " + str(y).ljust(6) + "".join(cells))

print()
print("完成 " + format(time.time() - t0, ".0f") + "s")
