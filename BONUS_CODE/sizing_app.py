import math
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Tuple, List

import pandas as pd
import streamlit as st

try:
    import databento as db
except ImportError:
    db = None


# ============================================================
# Product catalogue
# ============================================================

@dataclass(frozen=True)
class ProductSpec:
    key: str
    label: str
    parent_symbol: str
    micro_pair_key: Optional[str] = None


PRODUCTS: Dict[str, ProductSpec] = {
    "ES": ProductSpec("ES", "E-mini S&P 500", "ES.FUT", "MES"),
    "MES": ProductSpec("MES", "Micro E-mini S&P 500", "MES.FUT", "ES"),
    "NQ": ProductSpec("NQ", "E-mini Nasdaq-100", "NQ.FUT", "MNQ"),
    "MNQ": ProductSpec("MNQ", "Micro E-mini Nasdaq-100", "MNQ.FUT", "NQ"),
    "YM": ProductSpec("YM", "E-mini Dow", "YM.FUT", "MYM"),
    "MYM": ProductSpec("MYM", "Micro E-mini Dow", "MYM.FUT", "YM"),
    "RTY": ProductSpec("RTY", "E-mini Russell 2000", "RTY.FUT", "M2K"),
    "M2K": ProductSpec("M2K", "Micro E-mini Russell 2000", "M2K.FUT", "RTY"),
    "GC": ProductSpec("GC", "Gold", "GC.FUT", "MGC"),
    "MGC": ProductSpec("MGC", "Micro Gold", "MGC.FUT", "GC"),
    "SI": ProductSpec("SI", "Silver", "SI.FUT", "SIL"),
    "SIL": ProductSpec("SIL", "Micro Silver", "SIL.FUT", "SI"),
    "CL": ProductSpec("CL", "WTI Crude Oil", "CL.FUT", "MCL"),
    "MCL": ProductSpec("MCL", "Micro WTI Crude Oil", "MCL.FUT", "CL"),
    "NG": ProductSpec("NG", "Henry Hub Natural Gas", "NG.FUT", "MNG"),
    "MNG": ProductSpec("MNG", "Micro Henry Hub Natural Gas", "MNG.FUT", "NG"),
    "HG": ProductSpec("HG", "Copper", "HG.FUT", "MHG"),
    "MHG": ProductSpec("MHG", "Micro Copper", "MHG.FUT", "HG"),
}


# ============================================================
# Utility helpers
# ============================================================

def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ns_to_dt(value) -> Optional[pd.Timestamp]:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except TypeError:
        pass
    try:
        return pd.to_datetime(value, utc=True)
    except Exception:
        return None


def floor_non_negative(value: float) -> int:
    if value <= 0 or math.isnan(value):
        return 0
    return max(0, math.floor(value))


def safe_float(value, default: float = 0.0) -> float:
    try:
        if value is None or (hasattr(pd, "isna") and pd.isna(value)):
            return default
        return float(value)
    except Exception:
        return default


def pretty_dt(ts: Optional[pd.Timestamp]) -> str:
    if ts is None:
        return "N/A"
    try:
        return ts.tz_convert("UTC").strftime("%Y-%m-%d %H:%M:%S UTC")
    except Exception:
        return str(ts)


# ============================================================
# Databento access layer
# ============================================================

@st.cache_resource(show_spinner=False)
def get_historical_client(api_key: str):
    if db is None:
        raise ImportError(
            "The databento package is not installed. Run: pip install databento"
        )
    return db.Historical(api_key)


def request_definition_df(
    client,
    dataset: str,
    symbol: str,
    stype_in: str,
    start: Optional[str] = None,
    end: Optional[str] = None,
) -> pd.DataFrame:
    if start is None:
        start = (utc_now() - timedelta(days=5)).strftime("%Y-%m-%d")
    kwargs = dict(
        dataset=dataset,
        schema="definition",
        stype_in=stype_in,
        symbols=[symbol],
        start=start,
    )
    if end is not None:
        kwargs["end"] = end
    data = client.timeseries.get_range(**kwargs)
    df = data.to_df()
    if df is None or df.empty:
        return pd.DataFrame()
    return df.reset_index()


def request_ohlcv_df(
    client,
    dataset: str,
    symbol: str,
    stype_in: str,
    schema: str = "ohlcv-1m",
    lookback_days: int = 5,
) -> pd.DataFrame:
    start = (utc_now() - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
    data = client.timeseries.get_range(
        dataset=dataset,
        schema=schema,
        stype_in=stype_in,
        symbols=[symbol],
        start=start,
    )
    df = data.to_df()
    if df is None or df.empty:
        return pd.DataFrame()
    return df.reset_index()


def compute_tick_value_from_definition(row: pd.Series) -> float:
    tick_size = safe_float(row.get("min_price_increment"))
    unit_qty = safe_float(row.get("unit_of_measure_qty"))
    exchange = str(row.get("exchange", "")).upper()

    tick_value = tick_size * unit_qty

    # Databento notes that many CBOT products quote unit_of_measure_qty in cents,
    # so a 0.01 scaling is often needed there.
    if exchange == "XCBT":
        tick_value *= 0.01

    return tick_value


def choose_latest_definition_row(df: pd.DataFrame) -> Optional[pd.Series]:
    if df.empty:
        return None

    work = df.copy()

    if "security_update_action" in work.columns:
        work = work[work["security_update_action"].fillna("A") != "D"]

    # When parent symbology is used, avoid common spread patterns if possible.
    if "raw_symbol" in work.columns:
        no_spread_mask = ~work["raw_symbol"].astype(str).str.contains(r"[-: ]", regex=True)
        outright = work[no_spread_mask]
        if not outright.empty:
            work = outright

    if "expiration" in work.columns:
        work["expiration_dt"] = work["expiration"].apply(ns_to_dt)
        now = utc_now()
        active = work[work["expiration_dt"].isna() | (work["expiration_dt"] >= now)]
        if not active.empty:
            work = active.sort_values(["expiration_dt", "ts_recv"], ascending=[True, False])
            return work.iloc[0]

    ts_col = "ts_recv" if "ts_recv" in work.columns else None
    if ts_col is not None:
        work["ts_recv"] = work["ts_recv"].apply(ns_to_dt)
        work = work.sort_values("ts_recv", ascending=False)
    return work.iloc[0]


def get_latest_price(
    client,
    dataset: str,
    symbol: str,
    stype_in: str,
) -> Tuple[Optional[float], Optional[pd.Timestamp], str]:
    minute_df = request_ohlcv_df(
        client=client,
        dataset=dataset,
        symbol=symbol,
        stype_in=stype_in,
        schema="ohlcv-1m",
        lookback_days=5,
    )
    if not minute_df.empty:
        row = minute_df.sort_values("ts_event").iloc[-1]
        return safe_float(row.get("close")), ns_to_dt(row.get("ts_event")), "ohlcv-1m"

    daily_df = request_ohlcv_df(
        client=client,
        dataset=dataset,
        symbol=symbol,
        stype_in=stype_in,
        schema="ohlcv-1d",
        lookback_days=30,
    )
    if not daily_df.empty:
        row = daily_df.sort_values("ts_event").iloc[-1]
        return safe_float(row.get("close")), ns_to_dt(row.get("ts_event")), "ohlcv-1d"

    return None, None, "N/A"


def get_contract_snapshot(
    api_key: str,
    dataset: str,
    parent_symbol: str,
    roll_rule: str,
) -> Dict:
    client = get_historical_client(api_key)

    root = parent_symbol.split(".")[0].strip().upper()
    continuous_symbol = f"{root}.{roll_rule}.0"

    # First try continuous symbology so the sizing engine targets the front/lead contract.
    definition_df = request_definition_df(
        client=client,
        dataset=dataset,
        symbol=continuous_symbol,
        stype_in="continuous",
    )
    definition_row = choose_latest_definition_row(definition_df)

    resolved_via = "continuous"
    if definition_row is None:
        # Fallback: pull parent definitions and choose the nearest outright contract.
        definition_df = request_definition_df(
            client=client,
            dataset=dataset,
            symbol=parent_symbol,
            stype_in="parent",
        )
        definition_row = choose_latest_definition_row(definition_df)
        resolved_via = "parent_fallback"

    if definition_row is None:
        raise ValueError(
            f"No contract definition could be resolved for {parent_symbol} on {dataset}."
        )

    raw_symbol = str(definition_row.get("raw_symbol", continuous_symbol))
    exchange = str(definition_row.get("exchange", ""))
    expiration_dt = ns_to_dt(definition_row.get("expiration"))
    ts_recv_dt = ns_to_dt(definition_row.get("ts_recv"))

    tick_size = safe_float(definition_row.get("min_price_increment"))
    tick_value = compute_tick_value_from_definition(definition_row)

    if tick_size <= 0:
        raise ValueError(f"Tick size was not valid for {parent_symbol}.")

    point_value = tick_value / tick_size if tick_size > 0 else 0.0

    price, price_ts, price_schema = get_latest_price(
        client=client,
        dataset=dataset,
        symbol=continuous_symbol if resolved_via == "continuous" else raw_symbol,
        stype_in="continuous" if resolved_via == "continuous" else "raw_symbol",
    )

    return {
        "parent_symbol": parent_symbol,
        "root": root,
        "continuous_symbol": continuous_symbol,
        "resolved_via": resolved_via,
        "raw_symbol": raw_symbol,
        "exchange": exchange,
        "expiration": expiration_dt,
        "definition_ts": ts_recv_dt,
        "price": price,
        "price_ts": price_ts,
        "price_schema": price_schema,
        "tick_size": tick_size,
        "tick_value": tick_value,
        "point_value": point_value,
        "asset": definition_row.get("asset"),
        "instrument_class": definition_row.get("instrument_class"),
        "underlying": definition_row.get("underlying"),
        "currency": definition_row.get("currency"),
        "unit_of_measure_qty": safe_float(definition_row.get("unit_of_measure_qty")),
    }


# ============================================================
# Risk sizing engine
# ============================================================

def calc_full_kelly_fraction(
    win_rate_pct: float,
    avg_win_r: float,
    avg_loss_r: float,
) -> float:
    p = win_rate_pct / 100.0
    q = 1.0 - p

    if not (0 < p < 1):
        return 0.0
    if avg_win_r <= 0 or avg_loss_r <= 0:
        return 0.0

    b = avg_win_r / avg_loss_r
    if b <= 0:
        return 0.0

    full_kelly = p - (q / b)
    return max(0.0, full_kelly)


def resolve_kelly_fraction(
    full_kelly_fraction: float,
    mode: str,
    fractional_percent: float,
    losing_streak_count: int,
) -> Tuple[float, str]:
    if full_kelly_fraction <= 0:
        return 0.0, "Kelly <= 0, so the engine returns zero risk."

    if mode == "Full Kelly":
        return full_kelly_fraction, "Using full Kelly."
    if mode == "Fractional Kelly":
        fraction = max(0.0, fractional_percent / 100.0)
        return full_kelly_fraction * fraction, f"Using {fractional_percent:.2f}% of full Kelly."
    if mode == "Kelly / losers in a row":
        n = max(1, int(losing_streak_count))
        return full_kelly_fraction / n, f"Using full Kelly divided by {n} losers in a row."
    return 0.0, "Unknown Kelly mode."


def size_contracts(
    portfolio_usd: float,
    stop_points: float,
    point_value: float,
    risk_budget_fraction: float,
) -> Dict[str, float]:
    if portfolio_usd <= 0:
        raise ValueError("Portfolio value must be > 0.")
    if stop_points <= 0:
        raise ValueError("Stop distance in points must be > 0.")
    if point_value <= 0:
        raise ValueError("Point value must be > 0.")
    if risk_budget_fraction < 0:
        raise ValueError("Risk budget fraction cannot be negative.")

    risk_budget_usd = portfolio_usd * risk_budget_fraction
    risk_per_contract_usd = stop_points * point_value
    contracts = floor_non_negative(risk_budget_usd / risk_per_contract_usd)

    actual_risk_usd = contracts * risk_per_contract_usd
    unused_risk_usd = max(0.0, risk_budget_usd - actual_risk_usd)

    return {
        "risk_budget_usd": risk_budget_usd,
        "risk_per_contract_usd": risk_per_contract_usd,
        "contracts": contracts,
        "actual_risk_usd": actual_risk_usd,
        "unused_risk_usd": unused_risk_usd,
    }


def build_result_row(
    snapshot: Dict,
    portfolio_usd: float,
    stop_points: float,
    risk_budget_fraction: float,
    manual_price_override: Optional[float] = None,
    manual_tick_size_override: Optional[float] = None,
    manual_tick_value_override: Optional[float] = None,
) -> Dict:
    tick_size = (
        manual_tick_size_override
        if manual_tick_size_override is not None and manual_tick_size_override > 0
        else snapshot["tick_size"]
    )
    tick_value = (
        manual_tick_value_override
        if manual_tick_value_override is not None and manual_tick_value_override > 0
        else snapshot["tick_value"]
    )

    if tick_size <= 0:
        raise ValueError(f"Invalid tick size for {snapshot['root']}.")
    if tick_value <= 0:
        raise ValueError(f"Invalid tick value for {snapshot['root']}.")

    point_value = tick_value / tick_size
    stop_ticks = stop_points / tick_size

    sized = size_contracts(
        portfolio_usd=portfolio_usd,
        stop_points=stop_points,
        point_value=point_value,
        risk_budget_fraction=risk_budget_fraction,
    )

    price = manual_price_override if manual_price_override is not None and manual_price_override > 0 else snapshot["price"]
    notional_per_contract = price * point_value if price is not None else None
    total_notional = notional_per_contract * sized["contracts"] if notional_per_contract is not None else None

    return {
        "Product": snapshot["root"],
        "Parent": snapshot["parent_symbol"],
        "Continuous code": snapshot["continuous_symbol"],
        "Resolved raw symbol": snapshot["raw_symbol"],
        "Exchange": snapshot["exchange"],
        "Expiration": snapshot["expiration"].strftime("%Y-%m-%d") if snapshot["expiration"] is not None else "N/A",
        "Price": round(price, 6) if price is not None else None,
        "Tick size": round(tick_size, 8),
        "Tick value ($)": round(tick_value, 4),
        "Point value ($)": round(point_value, 4),
        "Stop (pts)": round(stop_points, 6),
        "Stop (ticks)": round(stop_ticks, 2),
        "Risk/contract ($)": round(sized["risk_per_contract_usd"], 2),
        "Risk budget ($)": round(sized["risk_budget_usd"], 2),
        "Contracts": int(sized["contracts"]),
        "Actual risk used ($)": round(sized["actual_risk_usd"], 2),
        "Unused risk ($)": round(sized["unused_risk_usd"], 2),
        "Notional/contract ($)": round(notional_per_contract, 2) if notional_per_contract is not None else None,
        "Total notional ($)": round(total_notional, 2) if total_notional is not None else None,
        "Price source": snapshot["price_schema"],
        "Price timestamp": pretty_dt(snapshot["price_ts"]),
        "Definition timestamp": pretty_dt(snapshot["definition_ts"]),
        "Resolved via": snapshot["resolved_via"],
    }


# ============================================================
# Streamlit UI
# ============================================================

def render_metric_block(row: Dict, title: str) -> None:
    st.subheader(title)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Contracts", row["Contracts"])
    c2.metric("Risk / contract", f"${row['Risk/contract ($)']:,.2f}")
    c3.metric("Risk budget", f"${row['Risk budget ($)']:,.2f}")
    c4.metric("Actual risk used", f"${row['Actual risk used ($)']:,.2f}")

    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Tick size", row["Tick size"])
    c6.metric("Tick value", f"${row['Tick value ($)']:,.4f}")
    c7.metric("Point value", f"${row['Point value ($)']:,.4f}")
    c8.metric("Stop ticks", row["Stop (ticks)"])

    if row["Price"] is not None:
        c9, c10, c11, c12 = st.columns(4)
        c9.metric("Price", f"{row['Price']}")
        c10.metric("Notional / contract", f"${row['Notional/contract ($)']:,.2f}")
        c11.metric("Total notional", f"${row['Total notional ($)']:,.2f}")
        c12.metric("Unused risk", f"${row['Unused risk ($)']:,.2f}")

    with st.expander(f"{title} details", expanded=False):
        st.json(row)


def render_header() -> None:
    st.set_page_config(page_title="Futures Risk Sizer Engine", layout="wide")
    st.title("Futures Risk Sizer Engine")
    st.caption(
        "Databento-backed Streamlit app for futures position sizing with fixed fractional and Kelly-based sizing."
    )

    st.markdown(
        """
        **What this app does**
        - Pulls contract metadata from Databento
        - Pulls a recent price from Databento minute or daily bars
        - Sizes contracts from your portfolio value and stop distance
        - Floors contracts down to whole futures contracts
        - Shows the selected product and, where available, its micro sibling
        """
    )


def app():
    render_header()

    with st.sidebar:
        st.header("Inputs")

        api_key = st.text_input(
            "Databento API key",
            value=os.getenv("DATABENTO_API_KEY", ""),
            type="password",
            help="You can also set DATABENTO_API_KEY in your environment.",
        )

        dataset = st.text_input("Dataset", value="GLBX.MDP3")

        product_mode = st.radio(
            "Product input mode",
            ["Preset product", "Manual parent symbol"],
            horizontal=False,
        )

        selected_product_key = None
        paired_micro_parent = None

        if product_mode == "Preset product":
            selected_product_key = st.selectbox(
                "Product",
                options=list(PRODUCTS.keys()),
                format_func=lambda k: f"{k} — {PRODUCTS[k].label}",
            )
            parent_symbol = PRODUCTS[selected_product_key].parent_symbol
            pair_key = PRODUCTS[selected_product_key].micro_pair_key
            paired_micro_parent = PRODUCTS[pair_key].parent_symbol if pair_key else None
        else:
            parent_symbol = st.text_input(
                "Parent symbol",
                value="ES.FUT",
                help="Examples: ES.FUT, MES.FUT, NQ.FUT, CL.FUT, GC.FUT",
            ).strip().upper()
            paired_micro_parent = st.text_input(
                "Optional paired micro/full symbol",
                value="MES.FUT",
                help="Optional. Leave blank if you do not want the paired comparison row.",
            ).strip().upper() or None

        roll_rule_label = st.selectbox(
            "Continuous contract roll rule",
            options=[
                ("c", "Calendar front month (.c.0)"),
                ("n", "Lead month by open interest (.n.0)"),
                ("v", "Lead month by volume (.v.0)"),
            ],
            format_func=lambda x: x[1],
        )
        roll_rule = roll_rule_label[0]

        portfolio_usd = st.number_input("Portfolio value ($)", min_value=0.0, value=100000.0, step=1000.0)
        stop_points = st.number_input("Stop distance (points)", min_value=0.0, value=10.0, step=0.25)

        sizing_family = st.radio(
            "Sizing method",
            options=["Fixed fractional", "Kelly"],
            horizontal=True,
        )

        fixed_fraction_pct = None
        full_kelly_fraction = 0.0
        chosen_fraction = 0.0
        kelly_comment = "Not used."
        kelly_mode = None

        if sizing_family == "Fixed fractional":
            fixed_fraction_pct = st.number_input(
                "Risk per trade (%)",
                min_value=0.0,
                value=1.0,
                step=0.1,
            )
            chosen_fraction = fixed_fraction_pct / 100.0
        else:
            win_rate_pct = st.number_input("Win rate (%)", min_value=0.0, max_value=100.0, value=50.0, step=1.0)
            avg_win_r = st.number_input("Average win (R)", min_value=0.0, value=1.5, step=0.1)
            avg_loss_r = st.number_input("Average loss (R)", min_value=0.0, value=1.0, step=0.1)

            full_kelly_fraction = calc_full_kelly_fraction(
                win_rate_pct=win_rate_pct,
                avg_win_r=avg_win_r,
                avg_loss_r=avg_loss_r,
            )

            kelly_mode = st.radio(
                "Kelly mode",
                options=["Full Kelly", "Fractional Kelly", "Kelly / losers in a row"],
                horizontal=False,
            )

            fractional_percent = 50.0
            losing_streak_count = 4

            if kelly_mode == "Fractional Kelly":
                fractional_percent = st.number_input(
                    "Fraction of Kelly to use (%)",
                    min_value=0.0,
                    value=50.0,
                    step=5.0,
                )
            elif kelly_mode == "Kelly / losers in a row":
                losing_streak_count = st.number_input(
                    "Losers in a row divisor",
                    min_value=1,
                    value=4,
                    step=1,
                )

            chosen_fraction, kelly_comment = resolve_kelly_fraction(
                full_kelly_fraction=full_kelly_fraction,
                mode=kelly_mode,
                fractional_percent=fractional_percent,
                losing_streak_count=losing_streak_count,
            )

        with st.expander("Optional manual overrides", expanded=False):
            manual_price_override = st.number_input(
                "Manual price override",
                min_value=0.0,
                value=0.0,
                step=0.25,
                help="Leave at 0 to use Databento price.",
            )
            manual_tick_size_override = st.number_input(
                "Manual tick size override",
                min_value=0.0,
                value=0.0,
                step=0.0001,
                format="%.6f",
                help="Leave at 0 to use Databento definition.",
            )
            manual_tick_value_override = st.number_input(
                "Manual tick value override ($)",
                min_value=0.0,
                value=0.0,
                step=0.01,
                format="%.4f",
                help="Leave at 0 to use Databento-derived tick value.",
            )

        calculate = st.button("Calculate size", type="primary", use_container_width=True)

    st.info(
        "Kelly note: this app interprets **Kelly / losers in a row** as `full Kelly ÷ losing streak count`. "
        "That is a conservative de-rating overlay, not a canonical finance formula."
    )

    if not calculate:
        st.stop()

    if not api_key:
        st.error("Please enter your Databento API key first.")
        st.stop()

    if portfolio_usd <= 0:
        st.error("Portfolio value must be greater than zero.")
        st.stop()

    if stop_points <= 0:
        st.error("Stop distance must be greater than zero.")
        st.stop()

    price_override = manual_price_override if manual_price_override > 0 else None
    tick_size_override = manual_tick_size_override if manual_tick_size_override > 0 else None
    tick_value_override = manual_tick_value_override if manual_tick_value_override > 0 else None

    with st.spinner("Pulling contract details and sizing the trade..."):
        try:
            primary_snapshot = get_contract_snapshot(
                api_key=api_key,
                dataset=dataset,
                parent_symbol=parent_symbol,
                roll_rule=roll_rule,
            )

            result_rows: List[Dict] = []
            primary_row = build_result_row(
                snapshot=primary_snapshot,
                portfolio_usd=portfolio_usd,
                stop_points=stop_points,
                risk_budget_fraction=chosen_fraction,
                manual_price_override=price_override,
                manual_tick_size_override=tick_size_override,
                manual_tick_value_override=tick_value_override,
            )
            result_rows.append(primary_row)

            paired_row = None
            if paired_micro_parent and paired_micro_parent != parent_symbol:
                try:
                    paired_snapshot = get_contract_snapshot(
                        api_key=api_key,
                        dataset=dataset,
                        parent_symbol=paired_micro_parent,
                        roll_rule=roll_rule,
                    )
                    paired_row = build_result_row(
                        snapshot=paired_snapshot,
                        portfolio_usd=portfolio_usd,
                        stop_points=stop_points,
                        risk_budget_fraction=chosen_fraction,
                        manual_price_override=None,  # keep the micro/full contract price native
                        manual_tick_size_override=None,
                        manual_tick_value_override=None,
                    )
                    result_rows.append(paired_row)
                except Exception as pair_exc:
                    st.warning(f"Paired symbol could not be resolved: {pair_exc}")

        except Exception as exc:
            st.exception(exc)
            st.stop()

    st.success("Sizing complete.")

    st.subheader("Sizing model summary")
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Portfolio", f"${portfolio_usd:,.2f}")
    s2.metric("Stop", f"{stop_points} pts")
    s3.metric("Sizing method", sizing_family)
    s4.metric("Risk fraction used", f"{chosen_fraction * 100:.4f}%")

    if sizing_family == "Kelly":
        k1, k2, k3 = st.columns(3)
        k1.metric("Full Kelly", f"{full_kelly_fraction * 100:.4f}%")
        k2.metric("Chosen Kelly", f"{chosen_fraction * 100:.4f}%")
        k3.metric("Kelly mode", kelly_mode)
        st.caption(kelly_comment)

    render_metric_block(primary_row, f"Primary contract — {primary_row['Product']}")
    if paired_row is not None:
        render_metric_block(paired_row, f"Paired comparison — {paired_row['Product']}")

    st.subheader("Comparison table")
    comparison_df = pd.DataFrame(result_rows)
    st.dataframe(comparison_df, use_container_width=True)

    st.subheader("Formula used")
    if sizing_family == "Fixed fractional":
        st.code(
            "risk_budget_$ = portfolio_$ * fixed_fraction\n"
            "risk_per_contract_$ = stop_points * point_value\n"
            "contracts = floor(risk_budget_$ / risk_per_contract_$)"
        )
    else:
        st.code(
            "b = avg_win_R / avg_loss_R\n"
            "full_kelly = max(0, p - (1 - p) / b)\n"
            "chosen_fraction = full_kelly | full_kelly * fraction | full_kelly / losers_in_a_row\n"
            "risk_budget_$ = portfolio_$ * chosen_fraction\n"
            "risk_per_contract_$ = stop_points * point_value\n"
            "contracts = floor(risk_budget_$ / risk_per_contract_$)"
        )

    st.subheader("Important caveats")
    st.markdown(
        """
        - This app sizes from **stop distance and contract economics**, not from broker margin.
        - Contracts are **rounded down** to whole numbers.
        - Databento-derived tick value is usually `tick_size * unit_of_measure_qty`. Some venues and some products need manual review.
        - If your product has unusual tick rules or non-standard specs, use the **manual overrides** block.
        - For futures, this app compares the selected product with its paired micro/full contract where available.
        """
    )


if __name__ == "__main__":
    app()
