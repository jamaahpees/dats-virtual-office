"""Perangkai tiga skenario sintesis — BUKU_PUTIH.md bagian 8.4.

Ini SATU-SATUNYA tempat lain (selain bot/synthesis.py) yang boleh mengimpor
bot.news DAN bot.quant sekaligus, karena tugasnya memang merangkai keduanya
menjadi decision_fn yang dipahami backtest.engine.

    B saja            veto_only         -- baseline, fundamental diabaikan total
    Sintesis gate     gate              -- default
    Sintesis weighted weighted

Selisih performa antar skenario pada DATA YANG SAMA inilah jawaban kuantitatif
atas pertanyaan "berapa persen news berperan" -- bukan persentase yang
ditetapkan di muka.

PERINGATAN: modul ini hanya mekanisme. Angka yang dihasilkan dari data sintetis
BUKAN klaim strategi profitable -- itu memerlukan data nyata yang lolos
verifikasi Fase 0 (lihat BUKU_PUTIH.md).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Mapping

import numpy as np
import pandas as pd

from bot.config import Config, STYLE_PRESETS
from bot.news.event_study import EventBeta
from bot.news.intermarket import bias_at
from bot.news.view import build_fundamental_view
from bot.news.news_sentiment import resolve_news_sentiment
from bot.quant.view import build_technical_view
from bot.quant.structure_view import build_structure_view
from bot.risk import RiskState, SymbolSpec
from bot.synthesis import MODES, synthesize
from backtest.engine import BacktestResult, CostModel, DecisionFn, run_backtest
from backtest.monte_carlo import permutation_test_total_pnl, resample_drawdown_pct

__all__ = ["ScenarioResult", "make_decision_fn", "run_all_scenarios", "comparison_table",
           "COMPARISON_MODES"]

# Ladder pembanding "seberapa besar peran news" (2-engine). Ini default
# run_all_scenarios — SENGAJA bukan synthesis.MODES: mode "hierarchy" (sistem
# 3-engine) adalah desain berbeda dan di-backtest secara EKSPLISIT (Fase E),
# bukan diam-diam ikut setiap comparison_table.
COMPARISON_MODES = ("veto_only", "gate", "weighted")


def make_decision_fn(
    calendar: pd.DataFrame,
    betas: Mapping[str, EventBeta],
    cfg: Config,
    cot: pd.DataFrame | None = None,
    cot_coefficient: float | None = None,
    intermarket_bias: float | pd.Series | None = None,
    news_sentiment: pd.DataFrame | None = None,
) -> DecisionFn:
    """Rangkai build_technical_view + build_fundamental_view + synthesize menjadi
    satu DecisionFn yang dipahami backtest.engine.run_backtest.

    calendar dan betas diteruskan APA ADANYA ke build_fundamental_view di setiap
    panggilan -- fungsi itu sendiri yang menyaring event berdasarkan released_at
    <= as_of (aturan arsitektur #5), jadi tidak ada look-ahead yang bocor di sini.

    intermarket_bias boleh berupa Series berindeks waktu (satu nilai per bar,
    keluaran bot.news.intermarket.intermarket_bias_series) atau satu skalar yang
    berlaku untuk seluruh periode. Bentuk Series adalah yang dipakai sejak v0.7 --
    Komponen C memang berdenyut tiap bar, dan `bias_at` selalu mengambil bar
    tertutup terakhir <= as_of sehingga tidak ada nilai masa depan yang bocor.
    """
    bias_is_series = isinstance(intermarket_bias, pd.Series)
    has_news_df = isinstance(news_sentiment, pd.DataFrame) and not news_sentiment.empty

    def _decision_fn(as_of: pd.Timestamp, m15_hist: pd.DataFrame, h4_hist: pd.DataFrame):
        technical = build_technical_view(m15_hist, h4_hist, cfg.technical)
        inter = bias_at(intermarket_bias, as_of) if bias_is_series else intermarket_bias
        # Komponen D — skor sentimen berita PRA-HITUNG, dipilih kausal (published_at
        # <= as_of) di dalam resolve_news_sentiment; tak ada look-ahead di sini.
        news_score = news_age = None
        if has_news_df:
            news_score, news_age, _n = resolve_news_sentiment(news_sentiment, as_of, cfg.fundamental)
        fundamental = build_fundamental_view(
            as_of=as_of.to_pydatetime() if isinstance(as_of, pd.Timestamp) else as_of,
            calendar=calendar,
            betas=betas,
            cfg=cfg.fundamental,
            cot=cot,
            cot_coefficient=cot_coefficient,
            intermarket_bias=inter,
            news_sentiment=news_score,
            news_age_hours=news_age,
        )
        # Mode "hierarchy"/"dynamic" (multi-engine): bangun engine Pola/Struktur
        # dari TF yang tersedia (sinyal + HTF), diberi label TF nyata agar
        # tf_trust cocok. Mode lain TIDAK menyentuh engine ini → jalur dua-engine
        # lama tetap identik.
        if cfg.decision.mode in ("hierarchy", "dynamic"):
            preset = STYLE_PRESETS.get(cfg.decision.style)
            sig_tf = (preset.signal_tf if preset and preset.signal_tf else "M15")
            htf_tf = (preset.htf_tf if preset and preset.htf_tf else "H4")
            bars_by_tf = {sig_tf: m15_hist, htf_tf: h4_hist}
            structure = build_structure_view(bars_by_tf, cfg.structure)
            return synthesize(technical, fundamental, cfg.decision, structure=structure)
        return synthesize(technical, fundamental, cfg.decision)

    return _decision_fn


@dataclass
class ScenarioResult:
    mode: str
    result: BacktestResult
    summary: dict
    max_drawdown_p95_pct: float
    permutation_p_value: float


def run_all_scenarios(
    m15: pd.DataFrame,
    h4: pd.DataFrame,
    calendar: pd.DataFrame,
    betas: Mapping[str, EventBeta],
    symbol_spec: SymbolSpec,
    cost_model: CostModel,
    base_cfg: Config,
    warmup_bars: int,
    initial_equity: float = 10_000.0,
    cot: pd.DataFrame | None = None,
    cot_coefficient: float | None = None,
    intermarket_bias: float | pd.Series | None = None,
    modes: tuple[str, ...] = COMPARISON_MODES,
    monte_carlo_iter: int = 10_000,
    monte_carlo_seed: int | None = None,
) -> dict[str, ScenarioResult]:
    """Jalankan run_backtest untuk setiap mode di `modes`, pada data yang PERSIS
    sama, lalu lampirkan diagnostik Monte Carlo (BUKU_PUTIH.md bagian 8.5) ke
    tiap hasil.
    """
    results: dict[str, ScenarioResult] = {}

    for mode in modes:
        cfg = replace(base_cfg, decision=replace(base_cfg.decision, mode=mode))
        decision_fn = make_decision_fn(
            calendar=calendar, betas=betas, cfg=cfg, cot=cot,
            cot_coefficient=cot_coefficient, intermarket_bias=intermarket_bias,
        )

        day0 = m15.index[warmup_bars].strftime("%Y-%m-%d")
        risk_state = RiskState(day=day0, equity_at_day_start=initial_equity, peak_equity=initial_equity)

        result = run_backtest(
            m15=m15, h4=h4, decision_fn=decision_fn, risk_state=risk_state,
            symbol_spec=symbol_spec, cost_model=cost_model, warmup_bars=warmup_bars,
            initial_equity=initial_equity, from_risk_cfg=cfg.risk,
        )

        pnls = np.array([t.net_pnl for t in result.closed_trades], dtype=float)

        if len(pnls) > 0:
            dd_dist = resample_drawdown_pct(
                pnls, initial_equity, n_iter=monte_carlo_iter, seed=monte_carlo_seed
            )
            dd_p95 = float(np.percentile(dd_dist, 95))
            perm = permutation_test_total_pnl(pnls, n_iter=monte_carlo_iter, seed=monte_carlo_seed)
            p_value = perm.p_value
        else:
            dd_p95 = 0.0
            p_value = 1.0

        results[mode] = ScenarioResult(
            mode=mode, result=result, summary=result.summary(),
            max_drawdown_p95_pct=dd_p95, permutation_p_value=p_value,
        )

    return results


def comparison_table(results: Mapping[str, ScenarioResult]) -> pd.DataFrame:
    """Tabel perbandingan BUKU_PUTIH.md bagian 8.4 -- selisih antar baris inilah
    kontribusi terukur tiap jalur, bukan persentase yang ditebak."""
    rows = []
    for mode, sr in results.items():
        rows.append(
            {
                "mode": mode,
                "n_trades": sr.summary["n_trades"],
                "total_pnl": round(sr.summary["total_pnl"], 2),
                "win_rate_pct": round(sr.summary["win_rate"], 1) if np.isfinite(sr.summary["win_rate"]) else None,
                "profit_factor": round(sr.summary["profit_factor"], 2) if np.isfinite(sr.summary["profit_factor"]) else None,
                "max_dd_pct": round(sr.summary["max_drawdown_pct"], 2),
                "max_dd_p95_mc_pct": round(sr.max_drawdown_p95_pct, 2),
                "sharpe": round(sr.summary["sharpe"], 2) if np.isfinite(sr.summary["sharpe"]) else None,
                "permutation_p": round(sr.permutation_p_value, 4),
                "significant": sr.permutation_p_value < 0.05,
            }
        )
    return pd.DataFrame(rows).set_index("mode")
