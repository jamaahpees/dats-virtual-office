"""Ceklist status ALGO 3-elemen (bot/algo_status.py) — murni, tanpa MT5.

Mengunci invarian anti-"terbalik":
- ON hanya bila KETIGA elemen hijau (toolbar ON + ekuitas nol TIDAK boleh ON).
- trade_api_disabled mematikan izin Trade API (element 2).
- Kotak ekuitas: bawah = ATR rendah, atas = ATR tinggi.
- Tanpa koneksi/kosong -> semua merah (tidak menipu ON).
"""

from types import SimpleNamespace

from bot.algo_status import equity_floor, read_algo_status, AlgoStatus
from bot.risk import SymbolSpec

# Spesifikasi XAUUSDm default spc untuk tes.
SPEC = SymbolSpec(
    name="XAUUSDm", digits=3, point=0.001,
    volume_min=0.01, volume_step=0.01, volume_max=100.0,
    trade_tick_value=0.1, trade_tick_size=0.001,
)


def _term(trade_allowed=True, trade_api_disabled=False, equity=0.0):
    """SimpleNamespace yang meniru objek MT5 terminal_info/account_info.

    Nama atribut PERSIS seperti MT5: `tradeapi_disabled` (satu kata), bukan
    `trade_api_disabled` — itu celah yang membuat test ikut salah dan
    laporan 'terbalik'. (Lihat bot/algo_status.py docstring.)
    """
    ti = SimpleNamespace(trade_allowed=trade_allowed,
                         tradeapi_disabled=trade_api_disabled)
    ai = SimpleNamespace(equity=equity)
    return read_algo_status(ti, ai, SPEC)


def test_ok_harus_tiga_hijau():
    st = _term(trade_allowed=True, trade_api_disabled=False, equity=20000.0)
    assert st.ok is True
    assert st.trade_allowed is True
    assert st.trade_api_ok is True
    assert st.equity_ok is True
    assert st.ready_label == "SIAP — semua cek hijau"


def test_toolbar_on_ekuitas_nol_TIDAK_ON():
    """Kasus yang jadi laporan 'terbalik': toolbar ON tapi order tetap NO_MONEY."""
    st = _term(trade_allowed=True, trade_api_disabled=False, equity=0.0)
    assert st.trade_allowed is True          # saklar toolbar memang ON
    assert st.ok is False                     # tapi ALGO tidak siap
    assert st.equity_ok is False
    assert not st.ready_label.startswith("SIAP —")


def test_trade_api_disabled_mematikan():
    st = _term(trade_allowed=True, trade_api_disabled=True, equity=20000.0)
    assert st.trade_api_ok is False
    assert st.ok is False


def test_ekuitas_bawah_vs_atas():
    """floor_lo (ATR rendah) < floor_hi (ATR tinggi); keduanya dihitung benar."""
    lo = equity_floor(2.0, 0.5, 0.01, 100.0, 5.0)
    hi = equity_floor(2.0, 0.5, 0.01, 100.0, 12.0)
    assert abs(lo - 2000.0) < 1e-6
    assert abs(hi - 4800.0) < 1e-6
    assert lo < hi


def test_ekuitas_di_ipis_atas():
    """Ekuitas di antara floor disikapi merah (belum cukup), bukan hijau."""
    st = _term(trade_allowed=True, trade_api_disabled=False, equity=3000.0)
    assert st.equity_ok is False
    assert st.ok is False


def test_tanpa_koneksi_semua_merah():
    st = read_algo_status(None, None, None)
    assert st.trade_allowed is False
    assert st.trade_api_ok is False
    assert st.equity_ok is False
    assert st.ok is False


def test_manual_override_true_mengungguli_flag_false():
    """MT5 build 6182 (Exness): flag terminal.trade_allowed macet False walau
    toolbar hijau. User meminta ceklist manual: manual_override=True (checkbox
    dicentang di GUI) paksa AutoTrading ON walau flag mentah masih False.
    """
    ti = SimpleNamespace(trade_allowed=False, tradeapi_disabled=False)
    ai = SimpleNamespace(equity=20000.0)
    st = read_algo_status(ti, ai, SPEC, manual_override=True)
    assert st.trade_allowed is True    # pernyataan manual user
    assert st.ok is True                # semua cek hijau


def test_manual_override_false_menutup_walau_flag_true():
    """Checkbox belum dicentang (manual_override=False) menutup AutoTrading
    walau flag ON — sesuai ekspektasi user: "jika diceklist artinya sdah
    diaktifkan"; belum dicecklist = belum diaktifkan.
    """
    ti = SimpleNamespace(trade_allowed=True, tradeapi_disabled=False)
    ai = SimpleNamespace(equity=20000.0)
    st = read_algo_status(ti, ai, SPEC, manual_override=False)
    assert st.trade_allowed is False
    assert st.ok is False


def test_manual_override_none_fallback_ke_flag():
    """manual_override=None (belum ada pernyataan user) -> pakai flag lama."""
    ti = SimpleNamespace(trade_allowed=True, tradeapi_disabled=False)
    ai = SimpleNamespace(equity=20000.0)
    st = read_algo_status(ti, ai, SPEC, manual_override=None)
    assert st.trade_allowed is True


def test_summary_map_kunci_lengkap():
    from bot.algo_status import summary_map
    st = _term(trade_allowed=True, trade_api_disabled=False, equity=20000.0)
    m = summary_map(st)
    for k in ("ok", "checks", "trade_allowed", "trade_api_ok", "equity_ok",
              "equity", "equity_floor_lo", "equity_floor_hi"):
        assert k in m
    assert isinstance(m["checks"], list)
    assert len(m["checks"]) == 3