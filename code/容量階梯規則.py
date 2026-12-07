# -*- coding: utf-8 -*-
"""容量階梯規則: 帳戶成長碰到可轉債流動性牆時, 該怎麼辦(可執行版)。

背景: V98 的可轉債腿(權重 40%)在設計槓數 6.6x 下, 實際部位 = 帳戶 x 2.64。
      10 檔等權重, 每檔目標 = 帳戶 x 0.264。當某檔目標超過它幾天的 20 日均量,
      這一腿就吃不下了 -> 必須有規則, 不能臨場亂改。

決策階梯(單向升級, 不降級; 只在「任一檔目標 > k x 該檔 20 日均量」時升級):
  step0  10 檔 / k=1.0   現行預設
  step1  20 檔 / k=1.0   加檔數(用較差的標的換容量)
  step2  30 檔 / k=1.0   再加檔
  step3  30 檔 / k=2.0   放寬到 2 日量(接受較差執行)
  step4  停利           超過上限的部分改放 4% 工具(模型上=閒置現金利率 2%->4%)

成本模型(這是本腳本的重點, 不是裝飾):
  每次調倉逐檔成交 Q_i = |u_i,new - u_i,old| x 曝險 x 帳戶
  參與率 rho_i = min(Q_i / ADV_i, 1); 單邊衝擊 = sigma_i,daily x sqrt(rho_i) x c
  c=1 是平方根法則的常用常數(假設), 腳本預設 c=1.0 並提供 c=0.5/2.0 敏感度。
  另加 10bp/邊 券商費。這一項取代 V98 sim() 裡的 ex*wCB*tdCB*FEE_B(避免重複計費);
  只收 10bp、不收衝擊時, 本腳本與 V98 的績效差 <1.5pp(已驗證)。

用法:
  python 容量階梯規則.py                 -> 用目前帳戶 500 萬, 印「現在在第幾階」+ 下一階觸發水位
  python 容量階梯規則.py --acct 3000     -> 改帳戶為 3,000 萬
  python 容量階梯規則.py --bt            -> 跑對照回測(固定10/20/30檔 vs 階梯, c=0.5/1/2)
  python 容量階梯規則.py --bt --acct 500,2000,5000,15000   -> 自訂資金表(單位: 萬)
"""
import sys, os, time, argparse, importlib.util
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
t0 = time.time()
HERE = "D:/AI專案/StockAgent/finlab/開發straget_0050_正二"
CACHE = "C:/Users/weni.liu/Documents/Codex/work/v99_prep.pkl"
STEPS = [(10, 1.0), (20, 1.0), (30, 1.0), (30, 2.0)]
spec = importlib.util.spec_from_file_location("v98w", os.path.join(HERE, "straget_0050_正二_V98_三腿簡化版.py"))
V = importlib.util.module_from_spec(spec); sys.modules["v98w"] = V
spec.loader.exec_module(V)
_pk = V._pk
ok, prm, clc, liq, nb = _pk["ok"], _pk["prem"], _pk["close"], _pk["liq"], _pk["nb"]
ci, cs = clc.index, list(clc.columns)
craw = clc.pct_change(); crt = craw.fillna(0.0)
elig = ok & (liq >= V.LIQ_MIN) & (nb.rolling(5, min_periods=3).mean() >= V.NB_MIN)
iso = ci.isocalendar()
gs = pd.Series(ci, index=ci).groupby([iso.year, iso.week]).tail(1)
br = np.zeros(len(ci), dtype=bool); br[ci.get_indexer(gs.values)] = True
ev, sv, lv = elig.values, prm.values, liq.values
LAG, WB, OOSD = V.LAG_CB, V.W_B, pd.Timestamp(V.OOS)


def fn(x, sp):
    try:
        return format(float(x), sp) if np.isfinite(float(x)) else "      nan"
    except Exception:
        return "      nan"


def build_topn(N):
    gr = np.zeros(len(ci)); tn = np.zeros(len(ci)); cu = np.zeros(len(cs)); W = []
    aw = np.full((len(ci), len(cs)), np.nan)
    crtv = crt.values
    for i in range(len(ci)):
        if br[i]:
            mv = ev[i] & np.isfinite(sv[i])
            od = [k for k in np.argsort(np.where(mv, sv[i], np.inf))[:N] if mv[k]]
            t2 = np.zeros(len(cs))
            if od:
                t2[od] = 1.0 / len(od); aw[i, od] = lv[i][od]
            tn[i] = np.abs(t2 - cu).sum(); cu = t2
        gr[i] = float((cu * crtv[i]).sum()); W.append(cu.copy())
    g = pd.Series(gr, index=ci).shift(LAG).fillna(0.0)
    g = g[g.index >= pd.Timestamp(V.START)]
    td = float(pd.Series(tn, index=ci).shift(LAG).fillna(0.0).mean())
    return g, td, pd.DataFrame(W, index=ci, columns=cs).shift(LAG), pd.DataFrame(aw, index=ci, columns=cs).ffill().shift(LAG)


g10, td10, W10, _ = build_topn(10)
_dg = float((g10 - V.gCB).abs().max())
_d1 = W10.reindex(V.CBW.index).values - V.CBW.values
_dw = float(np.abs(_d1[~np.isnan(_d1)]).max())
print("驗證 TOPN=10 == V98: |g-gCB|max = " + format(_dg, ".3e") + "  |W-CBW|max = " + format(_dw, ".3e")
      + "  td " + format(td10, ".6f") + " vs " + format(V.tdCB, ".6f"))
assert _dg < 1e-15 and _dw < 1e-15 and abs(td10 - V.tdCB) < 1e-15, "可調 TOPN 的建池與 V98 不一致"
B = V.build(); r1 = V.r1_of(B); L = V.fit(r1, V.DESIGN_MDD); idx = r1.index
EXb = V.sim(r1, L, True)[1]
A_ = (B["A"] * B["mul"]).reindex(idx).fillna(0.0).values
a0 = V.ADV_00631L.reindex(idx).values
n = len(idx); Lk = np.full(n, float(L))
FP = ("v3", len(ci), len(cs), len(idx), str(idx[-1].date()), round(float(L), 4))
PREP = None
if os.path.exists(CACHE):
    try:
        ob = pd.read_pickle(CACHE)
        if ob.get("fp") == FP:
            PREP, sig, KC = ob["prep"], ob["sig"], ob["KC"]
    except Exception:
        PREP = None
if PREP is None:
    PREP = {N: None for N in (10, 20, 30)}
    for N in (10, 20, 30):
        g, td, wm, ad = build_topn(N)
        PREP[N] = dict(gi=g.reindex(idx).fillna(0.0).values, td=td,
                       Wm=wm.reindex(idx).ffill().fillna(0.0).values, Ad=ad.reindex(idx).ffill().values)
    sg = craw.rolling(60, min_periods=40).std().shift(1).reindex(idx).values.astype(float)
    sg = np.where(np.isfinite(sg), sg, np.nanmedian(sg, axis=1)[:, None])
    sig = np.clip(sg, 0.0005, 0.03)
    keep = np.zeros(len(cs), dtype=bool)
    for N in (10, 20, 30):
        keep |= (PREP[N]["Wm"] > 0).any(axis=0)
    KC = np.where(keep)[0]
    for N in (10, 20, 30):
        PREP[N]["Wm"] = PREP[N]["Wm"][:, KC]; PREP[N]["Ad"] = PREP[N]["Ad"][:, KC]
    sig = sig[:, KC]
    pd.to_pickle(dict(fp=FP, prep=PREP, sig=sig, KC=KC), CACHE)
print("載入完成 " + format(time.time() - t0, ".0f") + "s   W_B=" + format(WB, ".2f") + "   槓數 " + format(L, ".2f")
      + "x   實際曝險 中位 " + format(float(EXb.median()), ".2f") + "x / 最大 " + format(float(EXb.max()), ".2f") + "x")


def run(steps, capital, c_imp=1.0, fee=True, ladder=True, cash_hi=0.04):
    out = np.empty(n); evl = []; fb = None; fb23 = None; maxrho = 0.0; short_ = 0; sh23 = 0; maxcost = 0.0
    eq = 1.0; pk = 1.0; w = 1.0; pex = 1.0; step = 0
    up = np.zeros(len(KC)); adv_p = np.full(len(KC), np.nan)
    for i in range(n):
        ex = float(Lk[i]) * w
        while True:
            N, k = steps[step]
            tgt = PREP[N]["Wm"][i] * WB
            adv = PREP[N]["Ad"][i]
            oka = np.isfinite(adv) & (adv > 0)
            capw = np.where(oka, k * adv / (ex * capital * eq), np.inf)
            u = np.where(tgt > 0, np.minimum(tgt, capw), 0.0)
            bind = bool(np.any(tgt > capw + 1e-12))
            if fb is None and bind:
                fb = (idx[i], capital * eq)
            if fb23 is None and bind and idx[i] >= OOSD:
                fb23 = (idx[i], capital * eq)
            if not (ladder and bind and step < len(steps) - 1):
                break
            step += 1
            evl.append((idx[i], step, steps[step][0], steps[step][1], capital * eq))
        wCB = float(u.sum()); gap = max(0.0, WB - wCB)
        if gap > 1e-9:
            short_ += 1
            if idx[i] >= OOSD:
                sh23 += 1
        ghi = gap if (step == len(steps) - 1 and len(steps) > 1) else 0.0
        adv_use = np.where(oka, adv, adv_p)
        oku = np.isfinite(adv_use) & (adv_use > 0)
        dQ = np.abs(u - up) * ex * capital * eq
        rho = np.where(oku, np.minimum(dQ / np.where(oku, adv_use, 1.0), 1.0), 0.0)
        msk = (dQ > 0) & oku
        cc = float(np.nansum(dQ * (np.where(msk, sig[i] * np.sqrt(rho) * c_imp, 0.0)
                                   + np.where(msk, V.FEE_B if fee else 0.0, 0.0))))
        if eq > 0:
            maxcost = max(maxcost, cc / (capital * eq))
        if msk.any():
            maxrho = max(maxrho, float(rho[msk].max()))
        out[i] = (ex * ((1.0 - WB) * A_[i] + wCB * PREP[steps[step][0]]["gi"][i] + (gap - ghi) * V.CASH_RATE / 252.0
                        + ghi * cash_hi / 252.0)
                  - max(ex - 1.0, 0.0) * V.FIN_RATE / 252.0 + max(1.0 - ex, 0.0) * V.CASH_RATE / 252.0
                  - (abs(ex - pex) * (1.0 - WB) * V.FEE_A if fee else 0.0)) - cc / (capital * eq)
        eq *= (1.0 + out[i]); pk = max(pk, eq); w = max(0.15, 1.0 + (eq / pk - 1.0) / 0.06); pex = ex
        up = u; adv_p = adv_use
    return (pd.Series(out, index=idx), evl, dict(eq=eq, fb=fb, fb23=fb23, maxrho=maxrho, short=short_,
                                                 sh23=sh23, maxcost=maxcost))


def decide(account, ex_now):
    dt_l, nm, amin, asum, arr = V.CBH[-1]
    print()
    print("=== 即時判斷: 帳戶 " + format(int(account / 1e4), ",d") + " 萬, 今天生效的曝險 " + format(ex_now, ".2f") + "x ===")
    print("    可轉債腿目標金額 = 帳戶 x " + format(WB, ".2f") + " x 曝險 = " + format(int(account * WB * ex_now / 1e4), ",d")
          + " 萬, 分 " + format(len(nm), "d") + " 檔 -> 每檔 " + format(int(account * WB * ex_now / len(nm) / 1e4), ",d") + " 萬")
    step = 0
    while step < len(STEPS) - 1:
        N, k = STEPS[step]
        if account * WB * ex_now / N > k * amin:
            step += 1
        else:
            break
    N, k = STEPS[step]
    print("    判定: step" + format(step, "d") + " -> 持有 " + format(N, "d") + " 檔, 單檔上限 k=" + format(k, ".1f")
          + " 日量" + ("(現行預設, 不用改)" if step == 0 else "  <== 要升級"))
    print("    今天這 " + format(len(nm), "d") + " 檔的 20 日均量(萬) 與單檔目標/日均量:")
    tg = account * WB * ex_now / len(nm)
    for j in np.argsort(arr):
        print("      " + str(nm[j]).ljust(10) + " 日均量 " + format(int(arr[j] / 1e4), "8,d") + " 萬   目標/日均量 "
              + format(tg / arr[j] * 100, "6.1f") + "%" + ("   <== 瓶頸檔" if arr[j] == amin else ""))
    print("    下一階觸發水位(帳戶要長到多大才升級):")
    _cases = [("今天曝險", ex_now), ("曝險中位", float(EXb.median())), ("曝險最大", float(EXb.max()))]
    _seen = []
    for lbl, exv in _cases:
        if any(abs(exv - z) < 0.01 for z in _seen):
            continue
        _seen.append(exv)
        s2 = 0
        while s2 < len(STEPS) - 1:
            N2, k2 = STEPS[s2]
            thr = k2 * amin * N2 / (exv * WB)
            if thr < account:
                s2 += 1
            else:
                break
        N3, k3 = STEPS[s2]
        thr3 = k3 * amin * N3 / (exv * WB) if s2 < len(STEPS) - 1 else float("nan")
        print("      " + (lbl + " " + format(exv, ".2f") + "x").ljust(24) + " 目前 step" + format(s2, "d") + " (" + format(N3, "d") + "檔 k=" + format(k3, ".1f")
              + ")   下一階觸發帳戶 = " + fn(thr3 / 1e4, ",.0f") + " 萬")
    print("    整條可轉債腿都放不下時的水位: " + format(int(1e4 * 0) + int(asum / (ex_now * WB) / 1e4), ",d") + " 萬 (今天曝險下)")


def line(tag, rr, st, nc=None):
    c, d, s = V.perf(rr, V.START)
    c5, d5, s5 = V.perf(rr[rr.index < V.CUT25], V.START)
    c23, d23, s23 = V.perf(rr[rr.index >= OOSD], OOSD)
    dr = (V.perf(nc, V.START)[0] - c) * 100 if nc is not None else float("nan")
    print("  " + tag.ljust(24) + " 全期 " + format(c * 100, "6.1f") + "%/" + format(d * 100, "6.1f") + "%/" + format(s, "4.2f")
          + "  到2025 " + format(c5 * 100, "6.1f") + "%/" + format(d5 * 100, "6.1f") + "%/" + format(s5, "4.2f")
          + "  2023+ " + format(c23 * 100, "6.1f") + "%/" + format(d23 * 100, "6.1f") + "%/" + format(s23, "4.2f")
          + "  成本 " + fn(dr, "5.1f") + "pp  截斷 " + format(st["short"], "4d") + "天  單日成本max "
          + fn(st["maxcost"] * 100, "4.2f") + "%")


def bt(caps, c_imp):
    cfgs = [("固定10檔 k=1.0", [(10, 1.0)], False), ("固定10檔 k=2.0", [(10, 2.0)], False),
            ("固定10檔 無上限", [(10, np.inf)], False), ("固定20檔 k=1.0", [(20, 1.0)], False),
            ("固定30檔 k=1.0", [(30, 1.0)], False), ("階梯 10>20>30>k2>4%", STEPS, True)]
    for capital in caps:
        print()
        print("=== 起始資金 " + format(int(capital / 1e4), ",d") + " 萬   衝擊常數 c=" + format(c_imp, ".1f") + " ===")
        free, _, _ = run([(10, np.inf)], capital, c_imp=0.0, fee=False, ladder=False)
        cf, df, sf = V.perf(free, V.START)
        print("  " + "無上限/無成本基準".ljust(24) + " 全期 " + format(cf * 100, "6.1f") + "%/" + format(df * 100, "6.1f")
              + "%/" + format(sf, "4.2f") + "   (這是 V98 的理論上限, 沒有流動性限制也沒有成本)")
        for N in (10, 20, 30):
            g0, _, _, _ = (None, None, None, None)
            nc, _, _ = run([(N, np.inf)], capital, c_imp=0.0, fee=False, ladder=False)
            cn, dn, sn = V.perf(nc, V.START)
            print("  " + ("只有" + format(N, "d") + "檔、無成本無上限").ljust(24) + " 全期 " + format(cn * 100, "6.1f") + "%/"
                  + format(dn * 100, "6.1f") + "%/" + format(sn, "4.2f") + "   (檔數稀釋效果的對照組)")
        res = {}
        for tag, st_, lad in cfgs:
            nc, _, _ = run(st_, capital, c_imp=0.0, fee=False, ladder=lad)
            rr, evl, stat = run(st_, capital, c_imp=c_imp, ladder=lad)
            res[tag] = (rr, evl, stat)
            line(tag, rr, stat, nc)
        rr, evl, stat = res["階梯 10>20>30>k2>4%"]
        print("     階梯升級日: " + ("(從未)" if not evl else ""))
        for (dt, s_, N_, k_, eqv) in evl:
            print("        " + str(dt.date()) + " -> " + format(N_, "d") + "檔 k=" + format(k_, ".1f") + "  當時帳戶 "
                  + format(int(eqv / 1e4), ",d") + " 萬")
        f1 = res["固定10檔 k=1.0"][2]["fb"]; f2 = res["固定10檔 k=1.0"][2]["fb23"]
        print("     固定10檔 k=1 第一次碰到牆: 全期 " + ("無" if f1 is None else str(f1[0].date()) + " @ " + format(int(f1[1] / 1e4), ",d") + " 萬")
              + "   2023+ " + ("無" if f2 is None else str(f2[0].date()) + " @ " + format(int(f2[1] / 1e4), ",d") + " 萬"))
        gain = V.perf(res["階梯 10>20>30>k2>4%"][0], V.START)[0] - V.perf(res["固定10檔 k=1.0"][0], V.START)[0]
        print("     階梯 vs 固定10檔 k=1: CAGR " + format(gain * 100, "+.1f") + "pp, 截斷天數 "
              + format(res["固定10檔 k=1.0"][2]["short"], "d") + " -> " + format(stat["short"], "d"))


ap = argparse.ArgumentParser(add_help=False,
               description="容量階梯規則: --acct 帳戶(萬, 可逗號分隔), --bt 跑回測, --c 衝擊常數")
ap.add_argument("--acct", default="500")
ap.add_argument("--bt", action="store_true")
ap.add_argument("--c", default="1.0")
A = ap.parse_args()
CAPS = [float(x) * 1e4 for x in str(A.acct).split(",")]
ex_now = float(EXb.iloc[-1])
if A.bt:
    bt(CAPS, float(A.c))
else:
    for ac in CAPS:
        decide(ac, ex_now)
    print()
    print("提醒: 上面的判定只用「今天的曝險」和「今天的均量」。曝險會隨策略縮放到 0.15x~" + format(L, ".2f")
          + "x, 均量會隨市場變, 所以真正的觸發要看實際下單那天。用 --bt 看歷史上一路怎麼走。")
print()
print("完成 " + format(time.time() - t0, ".0f") + "s")
