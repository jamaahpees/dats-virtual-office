"""Model ekonometrik: regresi, autokorelasi, heteroskedastisitas, ARIMA, GARCH.

Fungsi murni — tidak menyentuh API MT5. Tidak mengimpor `bot.news` maupun modul
lain di `bot.quant`, sehingga tidak menjadi jalur pintas antar-jalur.

MENGAPA BAGIAN INI YANG PALING BERNILAI DARI SELURUH KURIKULUM
---------------------------------------------------------------
Dua alasan konkret, keduanya terhubung ke temuan proyek sendiri.

**Pertama, GARCH memberi makan overlay yang BERHASIL.** Hasil positif pertama
proyek ini (BUKU_PUTIH.md v0.17) adalah vol targeting: ukuran posisi diskalakan
oleh volatilitas. Implementasi sekarang memakai simpangan baku 20 hari ke
BELAKANG — estimasi yang selalu terlambat, karena volatilitas mengelompok
(hari bergejolak diikuti hari bergejolak). GARCH memodelkan pengelompokan itu
secara eksplisit dan mem-forecast volatilitas BESOK. Ini satu-satunya arah di
kurikulum yang menyentuh komponen yang sudah terbukti bekerja.

**Kedua, uji autokorelasi seharusnya dijalankan LEBIH DULU.** Ljung-Box menjawab
"apakah return deret ini punya autokorelasi yang bisa dieksploitasi sama sekali".
Bila jawabannya tidak, tidak ada indikator momentum atau mean-reversion yang bisa
menghasilkan edge — dan 59 trial pertama proyek ini bisa dihemat. Menjalankan
diagnostik ini SEBELUM memilih keluarga strategi adalah pelajaran termahal yang
sudah dibayar.

CATATAN DEPENDENSI
------------------
ARIMA memakai `statsmodels` (sudah ada di venv). GARCH(1,1) ditulis sendiri
dengan MLE lewat `scipy.optimize` alih-alih memasang paket `arch`, konsisten
dengan aturan stack minimal di RENCANA.md §2.

CATATAN PEMAKAIAN PADA HARGA
-----------------------------
Seluruh model di sini mengasumsikan deret STASIONER. Harga tidak stasioner;
return-nya biasanya ya. Terapkan pada return, bukan pada harga mentah — dan
`adf_test()` disediakan justru untuk memeriksa asumsi itu, bukan sebagai hiasan.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

__all__ = [
    "OlsResult", "ols", "durbin_watson", "acf", "pacf", "ljung_box",
    "breusch_pagan", "adf_test", "log_linear_trend",
    "fit_arima", "Garch11Result", "fit_garch11", "forecast_volatility",
]


# ─────────────────────────────────────────────────────────────────────────────
# Regresi linier & dekomposisi SST = SSE + RSS
# ─────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class OlsResult:
    """Hasil OLS lengkap dengan dekomposisi varians.

    Penamaan mengikuti konvensi kurikulum: SST = SSE + RSS, dengan SSE bagian
    yang DIJELASKAN model dan RSS sisa yang tidak dijelaskan. Perhatikan bahwa
    sebagian literatur membalik arti kedua singkatan itu — di sini keduanya
    ditulis eksplisit di komentar supaya tidak ada ambiguitas.
    """

    beta: np.ndarray       # koefisien, termasuk intersep di posisi 0
    tstats: np.ndarray
    r_squared: float
    adj_r_squared: float
    sst: float             # total sum of squares
    sse: float             # explained (dijelaskan model)
    rss: float             # residual (tidak dijelaskan)
    n: int
    k: int                 # jumlah regressor tanpa intersep
    residuals: np.ndarray
    fitted: np.ndarray


def ols(y, X, add_intercept: bool = True) -> OlsResult:
    """OLS via least squares. X boleh 1-D (satu regressor) atau 2-D."""
    y_arr = np.asarray(y, dtype=float).ravel()
    X_arr = np.asarray(X, dtype=float)
    if X_arr.ndim == 1:
        X_arr = X_arr.reshape(-1, 1)

    mask = np.isfinite(y_arr) & np.isfinite(X_arr).all(axis=1)
    y_arr, X_arr = y_arr[mask], X_arr[mask]
    n, k = len(y_arr), X_arr.shape[1]

    design = np.column_stack([np.ones(n), X_arr]) if add_intercept else X_arr
    p = design.shape[1]
    if n <= p:
        raise ValueError(f"observasi ({n}) harus melebihi parameter ({p})")

    beta, *_ = np.linalg.lstsq(design, y_arr, rcond=None)
    fitted = design @ beta
    resid = y_arr - fitted

    rss = float(resid @ resid)
    sst = float(((y_arr - y_arr.mean()) ** 2).sum())
    sse = sst - rss
    dof = n - p

    # Matriks kovarians koefisien; pakai pinv agar regressor kolinear tidak
    # meledak jadi exception melainkan menghasilkan t-stat yang wajar.
    sigma2 = rss / dof if dof > 0 else np.nan
    xtx_inv = np.linalg.pinv(design.T @ design)
    se = np.sqrt(np.maximum(np.diag(xtx_inv) * sigma2, 0.0))
    with np.errstate(divide="ignore", invalid="ignore"):
        tstats = np.where(se > 0, beta / se, np.nan)

    r2 = sse / sst if sst > 0 else float("nan")
    adj = 1.0 - (1.0 - r2) * (n - 1) / dof if dof > 0 and np.isfinite(r2) else float("nan")

    return OlsResult(beta=beta, tstats=tstats, r_squared=r2, adj_r_squared=adj,
                     sst=sst, sse=sse, rss=rss, n=n, k=k,
                     residuals=resid, fitted=fitted)


def log_linear_trend(series: pd.Series) -> OlsResult:
    """Model tren log-linier: log(y) = a + b·t.

    Koefisien b adalah laju pertumbuhan majemuk per periode. Dipakai untuk
    memisahkan komponen drift dari fluktuasi — relevan karena temuan v0.17
    menunjukkan drift emas adalah sumber return yang nyata, sementara 62 trial
    gagal menemukan sesuatu di fluktuasinya.
    """
    s = pd.Series(series).dropna().astype(float)
    s = s[s > 0]
    return ols(np.log(s.to_numpy()), np.arange(len(s), dtype=float))


# ─────────────────────────────────────────────────────────────────────────────
# Autokorelasi
# ─────────────────────────────────────────────────────────────────────────────

def durbin_watson(residuals) -> float:
    """Statistik Durbin-Watson untuk autokorelasi lag-1 pada residual.

    ≈2 tidak ada autokorelasi; <2 positif; >2 negatif. Rentang 0–4.
    """
    e = np.asarray(residuals, dtype=float)
    e = e[np.isfinite(e)]
    if len(e) < 2:
        return float("nan")
    de = np.diff(e)
    denom = float(e @ e)
    return float((de @ de) / denom) if denom > 0 else float("nan")


def acf(series, nlags: int = 20) -> np.ndarray:
    """Autocorrelation function, lag 0..nlags (lag 0 selalu 1,0)."""
    x = np.asarray(pd.Series(series).dropna(), dtype=float)
    n = len(x)
    if n < 2:
        return np.full(nlags + 1, np.nan)
    x = x - x.mean()
    denom = float(x @ x)
    if denom <= 0:
        return np.full(nlags + 1, np.nan)
    return np.array([float(x[k:] @ x[:n - k]) / denom if k else 1.0
                     for k in range(min(nlags, n - 1) + 1)])


def pacf(series, nlags: int = 20) -> np.ndarray:
    """Partial ACF lewat rekursi Durbin-Levinson.

    Bedanya dari ACF: PACF menghilangkan pengaruh lag-lag di antaranya, sehingga
    ia yang dipakai memilih orde AR(p) — sementara ACF memilih orde MA(q).
    """
    r = acf(series, nlags)
    if not np.isfinite(r).all():
        return np.full(nlags + 1, np.nan)
    out = np.zeros(len(r))
    out[0] = 1.0
    if len(r) < 2:
        return out
    phi = np.zeros((len(r), len(r)))
    phi[1, 1] = r[1]
    out[1] = r[1]
    for k in range(2, len(r)):
        num = r[k] - sum(phi[k - 1, j] * r[k - j] for j in range(1, k))
        den = 1.0 - sum(phi[k - 1, j] * r[j] for j in range(1, k))
        phi[k, k] = num / den if abs(den) > 1e-12 else 0.0
        for j in range(1, k):
            phi[k, j] = phi[k - 1, j] - phi[k, k] * phi[k - 1, k - j]
        out[k] = phi[k, k]
    return out


def ljung_box(series, lags: int = 10) -> dict:
    """Uji Ljung-Box: apakah deret ini bisa dibedakan dari derau putih?

    H0: tidak ada autokorelasi sampai lag `lags`.
    p < 0,05 menolak H0 → ADA struktur yang berpotensi bisa dieksploitasi.

    Inilah uji yang seharusnya dijalankan SEBELUM membangun strategi momentum
    atau mean-reversion apa pun. Bila p besar pada return, tidak ada indikator
    yang bisa menemukan pola yang secara statistik tidak ada.
    """
    from scipy import stats as _st

    x = pd.Series(series).dropna().astype(float)
    n = len(x)
    if n <= lags + 1:
        return {"statistic": float("nan"), "p_value": float("nan"),
                "lags": lags, "n": n, "significant": False}
    r = acf(x, lags)[1:]
    k = np.arange(1, len(r) + 1)
    stat = float(n * (n + 2) * np.sum(r ** 2 / (n - k)))
    p = float(_st.chi2.sf(stat, df=len(r)))
    return {"statistic": stat, "p_value": p, "lags": len(r), "n": n,
            "significant": p < 0.05}


# ─────────────────────────────────────────────────────────────────────────────
# Heteroskedastisitas & stasioneritas
# ─────────────────────────────────────────────────────────────────────────────

def breusch_pagan(residuals, X) -> dict:
    """Uji Breusch-Pagan untuk heteroskedastisitas.

    H0: varians residual konstan (homoskedastik).
    p < 0,05 → varians BERUBAH seiring waktu, yang pada data keuangan hampir
    selalu terjadi. Konsekuensinya bukan sekadar akademis: t-stat OLS biasa
    menjadi terlalu optimis, sehingga koefisien bisa tampak signifikan padahal
    tidak. Seluruh gerbang signifikansi Jalur A memakai t-stat OLS, jadi uji ini
    relevan langsung terhadap keputusan proyek.
    """
    from scipy import stats as _st

    e = np.asarray(residuals, dtype=float).ravel()
    aux = ols(e ** 2, X)
    lm = aux.n * aux.r_squared
    p = float(_st.chi2.sf(lm, df=aux.k))
    return {"lm_statistic": float(lm), "p_value": p, "df": aux.k,
            "heteroskedastic": p < 0.05}


def adf_test(series, max_lag: int | None = None) -> dict:
    """Augmented Dickey-Fuller — uji stasioneritas (via statsmodels).

    H0: deret punya unit root (TIDAK stasioner).
    p < 0,05 → stasioner. Harga hampir selalu gagal uji ini; return biasanya
    lolos. Jalankan sebelum ARIMA/GARCH, karena keduanya mengasumsikan
    stasioneritas dan akan memberi hasil yang tampak masuk akal namun keliru
    bila asumsinya dilanggar.
    """
    from statsmodels.tsa.stattools import adfuller

    x = pd.Series(series).dropna().astype(float).to_numpy()
    if len(x) < 20:
        return {"statistic": float("nan"), "p_value": float("nan"),
                "stationary": False, "n": len(x)}
    kw = {"maxlag": max_lag} if max_lag is not None else {}
    # statsmodels 0.16 akan mengubah nilai balik adfuller dari tuple menjadi objek.
    # `result_object=False` mengunci bentuk tuple secara eksplisit; try/except
    # menjaga kompatibilitas dengan versi yang belum mengenal argumen itu.
    try:
        out = adfuller(x, autolag="AIC", result_object=False, **kw)
    except TypeError:
        out = adfuller(x, autolag="AIC", **kw)
    stat, p, used_lag, nobs, crit = out[0], out[1], out[2], out[3], out[4]
    return {"statistic": float(stat), "p_value": float(p), "used_lag": int(used_lag),
            "n": int(nobs), "critical_values": {k: float(v) for k, v in crit.items()},
            "stationary": p < 0.05}


# ─────────────────────────────────────────────────────────────────────────────
# ARIMA
# ─────────────────────────────────────────────────────────────────────────────

def fit_arima(series, order: tuple[int, int, int] = (1, 0, 0)):
    """Pasang ARIMA(p,d,q) memakai statsmodels.

    PERINGATAN yang lebih penting daripada API-nya: ARIMA memodelkan
    autokorelasi LINIER pada rata-rata. Bila `ljung_box()` pada return tidak
    signifikan, tidak ada yang bisa dimodelkan dan ARIMA hanya akan mencocokkan
    derau. Jalankan diagnostiknya lebih dulu.

    Mengembalikan objek hasil statsmodels apa adanya supaya `.summary()`,
    `.forecast()`, dan `.aic` tetap tersedia tanpa lapisan pembungkus yang
    menyembunyikan informasi.
    """
    from statsmodels.tsa.arima.model import ARIMA

    x = pd.Series(series).dropna().astype(float)
    return ARIMA(x, order=order).fit()


# ─────────────────────────────────────────────────────────────────────────────
# GARCH(1,1) — ditulis sendiri, tanpa paket `arch`
# ─────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Garch11Result:
    """Parameter GARCH(1,1): sigma²_t = omega + alpha·e²_{t−1} + beta·sigma²_{t−1}."""

    omega: float
    alpha: float
    beta: float
    log_likelihood: float
    persistence: float          # alpha + beta
    long_run_variance: float
    conditional_vol: np.ndarray  # sigma_t per periode (bukan varians)
    converged: bool

    @property
    def half_life(self) -> float:
        """Berapa periode sampai kejutan volatilitas meluruh separuh.

        Persistence mendekati 1 berarti guncangan bertahan sangat lama — ciri
        khas data keuangan, dan alasan mengapa estimasi vol ke belakang selalu
        terlambat menyesuaikan diri.
        """
        if not (0 < self.persistence < 1):
            return float("inf")
        return float(np.log(0.5) / np.log(self.persistence))


def fit_garch11(returns, scale: float = 100.0) -> Garch11Result:
    """Pasang GARCH(1,1) lewat maximum likelihood (Gaussian).

    Return diskalakan (default ×100 menjadi persen) sebelum optimasi. Tanpa itu,
    varians return harian berukuran 1e-4 dan optimasi numeriknya buruk — ini
    kegagalan yang sunyi, bukan yang melempar exception, jadi penskalaan
    dilakukan di sini alih-alih dipercayakan pada pemanggil.

    Kendala dipaksakan lewat parameterisasi: alpha, beta ≥ 0 dan alpha + beta < 1
    (syarat stasioneritas). Model tanpa syarat itu menghasilkan varians jangka
    panjang yang meledak.
    """
    from scipy.optimize import minimize

    r = pd.Series(returns).dropna().astype(float).to_numpy() * scale
    n = len(r)
    if n < 50:
        return Garch11Result(np.nan, np.nan, np.nan, np.nan, np.nan, np.nan,
                             np.array([]), False)

    r = r - r.mean()
    var0 = float(np.var(r))
    if var0 <= 0:
        return Garch11Result(np.nan, np.nan, np.nan, np.nan, np.nan, np.nan,
                             np.array([]), False)

    def neg_loglik(params):
        omega, alpha, beta = params
        if omega <= 0 or alpha < 0 or beta < 0 or alpha + beta >= 0.999:
            return 1e10
        sigma2 = np.empty(n)
        sigma2[0] = var0
        for t in range(1, n):
            sigma2[t] = omega + alpha * r[t - 1] ** 2 + beta * sigma2[t - 1]
        if not np.all(np.isfinite(sigma2)) or np.any(sigma2 <= 0):
            return 1e10
        return 0.5 * float(np.sum(np.log(sigma2) + r ** 2 / sigma2))

    # Titik awal konvensional: persistence tinggi, alpha kecil -- pola yang
    # hampir universal pada deret keuangan.
    x0 = np.array([var0 * 0.05, 0.08, 0.90])
    res = minimize(neg_loglik, x0, method="Nelder-Mead",
                   options={"maxiter": 4000, "xatol": 1e-8, "fatol": 1e-8})

    omega, alpha, beta = res.x
    persistence = alpha + beta

    sigma2 = np.empty(n)
    sigma2[0] = var0
    for t in range(1, n):
        sigma2[t] = omega + alpha * r[t - 1] ** 2 + beta * sigma2[t - 1]

    lr_var = omega / (1.0 - persistence) if persistence < 1 else float("inf")

    return Garch11Result(
        omega=float(omega), alpha=float(alpha), beta=float(beta),
        log_likelihood=float(-res.fun), persistence=float(persistence),
        long_run_variance=float(lr_var / scale**2),
        conditional_vol=np.sqrt(sigma2) / scale,
        converged=bool(res.success),
    )


def forecast_volatility(
    fit: Garch11Result, returns, horizon: int = 1, periods_per_year: int = 252,
    scale: float = 100.0,
) -> float:
    """Forecast volatilitas TERANUALISASI `horizon` periode ke depan.

    Inilah titik sambung ke overlay vol targeting (BUKU_PUTIH.md v0.17): versi
    sekarang memakai simpangan baku 20 hari ke belakang, yang menurut definisinya
    terlambat bereaksi terhadap perubahan rezim volatilitas. Forecast GARCH
    memandang ke depan.

    CATATAN DISIPLIN: menukar estimator volatilitas pada overlay yang sudah
    dipra-registrasi akan MEMBATALKAN status pra-registrasinya. Bila ingin
    dipakai, ia wajib menjadi pra-registrasi baru dengan kriteria yang dikunci
    lebih dulu — bukan penggantian diam-diam yang lalu dilaporkan angkanya.
    """
    if not np.isfinite(fit.omega) or fit.persistence >= 1:
        return float("nan")

    r = pd.Series(returns).dropna().astype(float).to_numpy() * scale
    if len(r) < 2:
        return float("nan")

    last_var = float(fit.conditional_vol[-1] * scale) ** 2 if fit.conditional_vol.size else float(np.var(r))
    lr_var = fit.omega / (1.0 - fit.persistence)

    # Rata-rata varians yang diharapkan sepanjang horizon; tiap langkah ke depan
    # meluruh dari varians sekarang menuju varians jangka panjang.
    total = sum(
        lr_var + (fit.persistence ** h) * (last_var - lr_var)
        for h in range(1, horizon + 1)
    )
    mean_var = total / horizon
    return float(np.sqrt(mean_var) / scale * np.sqrt(periods_per_year))
