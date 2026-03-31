import math
import os
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import requests
import streamlit as st


DEFAULT_TRADING_BASE_URL = os.getenv("APCA_API_BASE_URL", "https://paper-api.alpaca.markets")
DEFAULT_DATA_BASE_URL = os.getenv("APCA_API_DATA_URL", "https://data.alpaca.markets")
REQUEST_TIMEOUT = 20


RENKO_METHOD_OPTIONS = {
    "Daily implied move (recommended for short DTE)": "daily_implied_move",
    "Term-adjusted daily move": "term_adjusted_daily",
    "Total premium fraction (experimental)": "premium_fraction",
}

ROUNDING_MODE_OPTIONS = {
    "Nearest": "nearest",
    "Up": "up",
    "Down": "down",
}

TRADE_INTENT_OPTIONS = {
    "Fast / tactical": "fast_tactical",
    "Balanced swing": "balanced_swing",
    "Slow / positional": "slow_positional",
}

DTE_RULESETS: List[Dict[str, Any]] = [
    {
        "min_dte": 0,
        "max_dte": 10,
        "regime": "Short gamma / event swing",
        "method": "daily_implied_move",
        "fast_pct": 10,
        "medium_pct": 20,
        "slow_pct": 30,
        "term_reference_dte": 7,
        "term_alpha": 0.00,
        "note": (
            "Keep it simple. Use the daily implied move base. Do not overcomplicate short-dated structures "
            "with heavy term expansion."
        ),
    },
    {
        "min_dte": 11,
        "max_dte": 30,
        "regime": "Standard short swing",
        "method": "daily_implied_move",
        "fast_pct": 10,
        "medium_pct": 20,
        "slow_pct": 30,
        "term_reference_dte": 7,
        "term_alpha": 0.00,
        "note": (
            "Still anchored to daily implied move. This is the clean default regime for most shorter-dated stock and options work."
        ),
    },
    {
        "min_dte": 31,
        "max_dte": 60,
        "regime": "Balanced swing",
        "method": "term_adjusted_daily",
        "fast_pct": 10,
        "medium_pct": 20,
        "slow_pct": 30,
        "term_reference_dte": 14,
        "term_alpha": 0.15,
        "note": (
            "Start allowing a modest term expansion. Keep the bucket percentages stable before you start making them larger."
        ),
    },
    {
        "min_dte": 61,
        "max_dte": 120,
        "regime": "Longer swing / carry trade",
        "method": "term_adjusted_daily",
        "fast_pct": 12,
        "medium_pct": 24,
        "slow_pct": 36,
        "term_reference_dte": 21,
        "term_alpha": 0.20,
        "note": (
            "Longer DTE can justify broader blocks, but do it through measured term adjustment and slightly wider buckets rather than bluntly jumping to huge bricks."
        ),
    },
    {
        "min_dte": 121,
        "max_dte": 365,
        "regime": "Positional / deep duration",
        "method": "term_adjusted_daily",
        "fast_pct": 15,
        "medium_pct": 30,
        "slow_pct": 45,
        "term_reference_dte": 30,
        "term_alpha": 0.25,
        "note": (
            "This is now slow, positional territory. Bigger blocks are acceptable, but only if the chart still produces enough movement to be tradeable."
        ),
    },
]


METHOD_LABEL_LOOKUP = {value: key for key, value in RENKO_METHOD_OPTIONS.items()}


def get_env_value(*names: str) -> Optional[str]:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return None


API_KEY = get_env_value("APCA_API_KEY_ID", "ALPACA_API_KEY")
API_SECRET = get_env_value("APCA_API_SECRET_KEY", "ALPACA_SECRET_KEY")


def build_headers() -> Dict[str, str]:
    if not API_KEY or not API_SECRET:
        raise RuntimeError(
            "Missing Alpaca API credentials. Set APCA_API_KEY_ID and APCA_API_SECRET_KEY "
            "(or ALPACA_API_KEY / ALPACA_SECRET_KEY) in your environment."
        )
    return {
        "accept": "application/json",
        "APCA-API-KEY-ID": API_KEY,
        "APCA-API-SECRET-KEY": API_SECRET,
    }


HEADERS = build_headers()
SESSION = requests.Session()
SESSION.headers.update(HEADERS)


class AlpacaAPIError(RuntimeError):
    pass


def ensure_state_defaults() -> None:
    defaults = {
        "renko_method_label": list(RENKO_METHOD_OPTIONS.keys())[0],
        "highlighted_profile": "Medium",
        "fast_pct": 10,
        "medium_pct": 20,
        "slow_pct": 30,
        "rounding_increment": 0.10,
        "rounding_mode_label": "Nearest",
        "minimum_block": 0.0,
        "term_reference_dte": 14,
        "term_alpha": 0.15,
        "trade_intent_label": "Balanced swing",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


ensure_state_defaults()


def alpaca_get(base_url: str, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
    url = f"{base_url.rstrip('/')}/{path.lstrip('/')}"
    try:
        response = SESSION.get(url, params=params, timeout=REQUEST_TIMEOUT)
    except requests.RequestException as exc:
        raise AlpacaAPIError(f"Request failed for {url}: {exc}") from exc

    if not response.ok:
        detail = ""
        try:
            payload = response.json()
            detail = payload.get("message") or payload.get("error") or str(payload)
        except Exception:
            detail = response.text[:500]
        raise AlpacaAPIError(
            f"Alpaca returned HTTP {response.status_code} for {url}. {detail}"
        )

    try:
        return response.json()
    except ValueError as exc:
        raise AlpacaAPIError(f"Non-JSON response received from {url}") from exc


def to_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def mid_from_bid_ask(bid: Any, ask: Any) -> Optional[float]:
    bid_f = to_float(bid)
    ask_f = to_float(ask)

    valid_bid = bid_f is not None and bid_f > 0
    valid_ask = ask_f is not None and ask_f > 0

    if valid_bid and valid_ask:
        return (bid_f + ask_f) / 2.0
    if valid_bid:
        return bid_f
    if valid_ask:
        return ask_f
    return None


def parse_stock_price(snapshot: Dict[str, Any]) -> Tuple[Optional[float], str]:
    latest_trade = snapshot.get("latestTrade") or snapshot.get("latest_trade") or {}
    latest_quote = snapshot.get("latestQuote") or snapshot.get("latest_quote") or {}
    minute_bar = snapshot.get("minuteBar") or snapshot.get("minute_bar") or {}
    daily_bar = snapshot.get("dailyBar") or snapshot.get("daily_bar") or {}
    prev_daily_bar = snapshot.get("prevDailyBar") or snapshot.get("prev_daily_bar") or {}

    trade_price = to_float(latest_trade.get("p") or latest_trade.get("price"))
    if trade_price and trade_price > 0:
        return trade_price, "latest trade"

    quote_mid = mid_from_bid_ask(
        latest_quote.get("bp") or latest_quote.get("bid_price"),
        latest_quote.get("ap") or latest_quote.get("ask_price"),
    )
    if quote_mid and quote_mid > 0:
        return quote_mid, "latest quote midpoint"

    for source_name, source_obj in (
        ("minute bar close", minute_bar),
        ("daily bar close", daily_bar),
        ("previous daily bar close", prev_daily_bar),
    ):
        close_price = to_float(source_obj.get("c") or source_obj.get("close"))
        if close_price and close_price > 0:
            return close_price, source_name

    return None, "unavailable"


def parse_option_trade_price(trade_obj: Optional[Dict[str, Any]]) -> Optional[float]:
    if not trade_obj:
        return None
    return to_float(trade_obj.get("p") or trade_obj.get("price"))


def safe_date_from_string(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


@st.cache_data(ttl=60 * 60 * 12, show_spinner=False)
def load_options_enabled_assets() -> List[Dict[str, str]]:
    data = alpaca_get(
        DEFAULT_TRADING_BASE_URL,
        "/v2/assets",
        params={
            "status": "active",
            "asset_class": "us_equity",
            "attributes": "options_enabled",
        },
    )

    if not isinstance(data, list):
        raise AlpacaAPIError("Unexpected response from /v2/assets; expected a list.")

    assets: List[Dict[str, str]] = []
    for asset in data:
        if not isinstance(asset, dict):
            continue
        if not asset.get("tradable", True):
            continue
        symbol = str(asset.get("symbol", "")).upper().strip()
        if not symbol:
            continue
        assets.append(
            {
                "symbol": symbol,
                "name": str(asset.get("name", "")).strip(),
                "exchange": str(asset.get("exchange", "")).strip(),
            }
        )

    assets.sort(key=lambda x: x["symbol"])
    return assets


def get_stock_snapshot(symbol: str) -> Dict[str, Any]:
    return alpaca_get(DEFAULT_DATA_BASE_URL, f"/v2/stocks/{symbol}/snapshot")


def fetch_option_contracts(
    symbol: str,
    expiration_start: date,
    expiration_end: date,
    exact_expiry: Optional[date] = None,
) -> List[Dict[str, Any]]:
    contracts: List[Dict[str, Any]] = []
    page_token: Optional[str] = None

    while True:
        params: Dict[str, Any] = {
            "underlying_symbols": symbol,
            "status": "active",
            "limit": 100,
        }

        if exact_expiry is not None:
            expiry_str = exact_expiry.isoformat()
            params["expiration_date_gte"] = expiry_str
            params["expiration_date_lte"] = expiry_str
        else:
            params["expiration_date_gte"] = expiration_start.isoformat()
            params["expiration_date_lte"] = expiration_end.isoformat()

        if page_token:
            params["page_token"] = page_token

        payload = alpaca_get(DEFAULT_TRADING_BASE_URL, "/v2/options/contracts", params=params)
        batch = payload.get("option_contracts") or payload.get("contracts") or []
        if not isinstance(batch, list):
            raise AlpacaAPIError("Unexpected response from /v2/options/contracts; expected contract list.")

        contracts.extend(batch)
        page_token = payload.get("page_token") or payload.get("next_page_token")
        if not page_token:
            break

    filtered: List[Dict[str, Any]] = []
    for contract in contracts:
        if not isinstance(contract, dict):
            continue
        if not contract.get("tradable", True):
            continue
        exp = safe_date_from_string(contract.get("expiration_date"))
        if exp is None:
            continue
        if exact_expiry is not None and exp != exact_expiry:
            continue
        filtered.append(contract)

    return filtered


def choose_nearest_expiry(symbol: str, target_dte: int) -> date:
    today = date.today()
    target_expiry = today + timedelta(days=target_dte)

    for window in (3, 7, 14, 30, 60, 120, 240, 365):
        start = max(today, target_expiry - timedelta(days=window))
        end = target_expiry + timedelta(days=window)
        contracts = fetch_option_contracts(symbol, start, end)
        expiries = sorted(
            {
                exp
                for exp in (safe_date_from_string(contract.get("expiration_date")) for contract in contracts)
                if exp is not None
            }
        )
        if expiries:
            return min(expiries, key=lambda exp: (abs((exp - target_expiry).days), exp))

    raise AlpacaAPIError(
        f"No option expiries found for {symbol} near target DTE {target_dte}."
    )


def build_strike_map(contracts: List[Dict[str, Any]], option_type: str) -> Dict[float, List[Dict[str, Any]]]:
    strike_map: Dict[float, List[Dict[str, Any]]] = {}
    for contract in contracts:
        ctype = str(contract.get("type", "")).lower().strip()
        if ctype != option_type:
            continue
        strike = to_float(contract.get("strike_price"))
        if strike is None:
            continue
        strike_map.setdefault(strike, []).append(contract)
    return strike_map


def choose_best_contract_from_group(group: List[Dict[str, Any]]) -> Dict[str, Any]:
    def contract_sort_key(contract: Dict[str, Any]) -> Tuple[float, float, str]:
        open_interest = to_float(contract.get("open_interest")) or -1.0
        close_price = to_float(contract.get("close_price")) or -1.0
        symbol = str(contract.get("symbol", ""))
        return (-open_interest, -close_price, symbol)

    return sorted(group, key=contract_sort_key)[0]


def choose_atm_straddle_pair(contracts: List[Dict[str, Any]], spot_price: float) -> Tuple[float, Dict[str, Any], Dict[str, Any]]:
    calls_by_strike = build_strike_map(contracts, "call")
    puts_by_strike = build_strike_map(contracts, "put")

    common_strikes = sorted(set(calls_by_strike.keys()) & set(puts_by_strike.keys()))
    if not common_strikes:
        raise AlpacaAPIError("Could not find a matching call/put strike pair for the selected expiry.")

    atm_strike = min(common_strikes, key=lambda strike: (abs(strike - spot_price), strike))
    call_contract = choose_best_contract_from_group(calls_by_strike[atm_strike])
    put_contract = choose_best_contract_from_group(puts_by_strike[atm_strike])
    return atm_strike, call_contract, put_contract


def get_option_snapshots(symbols: List[str]) -> Dict[str, Any]:
    if not symbols:
        return {}

    payload = alpaca_get(
        DEFAULT_DATA_BASE_URL,
        "/v1beta1/options/snapshots",
        params={"symbols": ",".join(symbols)},
    )

    if isinstance(payload, dict):
        return payload.get("snapshots") or payload
    return {}


def get_option_latest_quotes(symbols: List[str]) -> Dict[str, Any]:
    if not symbols:
        return {}

    payload = alpaca_get(
        DEFAULT_DATA_BASE_URL,
        "/v1beta1/options/quotes/latest",
        params={"symbols": ",".join(symbols)},
    )

    if isinstance(payload, dict):
        return payload.get("quotes") or payload
    return {}


def resolve_option_price(
    contract_symbol: str,
    quote_map: Dict[str, Any],
    snapshot_map: Dict[str, Any],
    contract_meta: Dict[str, Any],
) -> Tuple[Optional[float], str, Optional[float], Optional[float], Optional[float]]:
    quote_obj = quote_map.get(contract_symbol) or {}
    snapshot_obj = snapshot_map.get(contract_symbol) or {}
    snapshot_quote = snapshot_obj.get("latestQuote") or snapshot_obj.get("latest_quote") or {}
    snapshot_trade = snapshot_obj.get("latestTrade") or snapshot_obj.get("latest_trade") or {}

    bid = (
        quote_obj.get("bp")
        or quote_obj.get("bid_price")
        or snapshot_quote.get("bp")
        or snapshot_quote.get("bid_price")
    )
    ask = (
        quote_obj.get("ap")
        or quote_obj.get("ask_price")
        or snapshot_quote.get("ap")
        or snapshot_quote.get("ask_price")
    )

    mid = mid_from_bid_ask(bid, ask)
    if mid and mid > 0:
        return mid, "latest quote midpoint", to_float(bid), to_float(ask), parse_option_trade_price(snapshot_trade)

    trade_price = parse_option_trade_price(snapshot_trade)
    if trade_price and trade_price > 0:
        return trade_price, "latest trade", to_float(bid), to_float(ask), trade_price

    close_price = to_float(contract_meta.get("close_price"))
    if close_price and close_price > 0:
        return close_price, "previous close", to_float(bid), to_float(ask), trade_price

    return None, "unavailable", to_float(bid), to_float(ask), trade_price


@st.cache_data(ttl=60, show_spinner=False)
def calculate_expected_move(symbol: str, target_dte: int) -> Dict[str, Any]:
    stock_snapshot = get_stock_snapshot(symbol)
    spot_price, stock_price_source = parse_stock_price(stock_snapshot)
    if spot_price is None:
        raise AlpacaAPIError(f"Could not resolve a current stock price for {symbol}.")

    chosen_expiry = choose_nearest_expiry(symbol, target_dte)
    expiry_contracts = fetch_option_contracts(
        symbol=symbol,
        expiration_start=chosen_expiry,
        expiration_end=chosen_expiry,
        exact_expiry=chosen_expiry,
    )
    if not expiry_contracts:
        raise AlpacaAPIError(f"No contracts returned for {symbol} on expiry {chosen_expiry}.")

    atm_strike, call_contract, put_contract = choose_atm_straddle_pair(expiry_contracts, spot_price)

    call_symbol = str(call_contract.get("symbol", "")).strip()
    put_symbol = str(put_contract.get("symbol", "")).strip()
    if not call_symbol or not put_symbol:
        raise AlpacaAPIError("Selected ATM option contracts were missing symbols.")

    quote_map = get_option_latest_quotes([call_symbol, put_symbol])
    snapshot_map = get_option_snapshots([call_symbol, put_symbol])

    call_price, call_price_source, call_bid, call_ask, call_last = resolve_option_price(
        call_symbol, quote_map, snapshot_map, call_contract
    )
    put_price, put_price_source, put_bid, put_ask, put_last = resolve_option_price(
        put_symbol, quote_map, snapshot_map, put_contract
    )

    if call_price is None or put_price is None:
        raise AlpacaAPIError(
            f"Could not resolve both call and put prices for {symbol} {chosen_expiry}."
        )

    straddle_premium = call_price + put_price
    expected_move_dollars = straddle_premium
    expected_move_percent = (expected_move_dollars / spot_price) * 100.0
    actual_dte = (chosen_expiry - date.today()).days
    daily_implied_move = straddle_premium / math.sqrt(max(1, actual_dte))

    return {
        "symbol": symbol,
        "spot_price": spot_price,
        "stock_price_source": stock_price_source,
        "target_dte": target_dte,
        "actual_dte": actual_dte,
        "expiry": chosen_expiry.isoformat(),
        "atm_strike": atm_strike,
        "call_symbol": call_symbol,
        "put_symbol": put_symbol,
        "call_price": call_price,
        "put_price": put_price,
        "call_price_source": call_price_source,
        "put_price_source": put_price_source,
        "call_bid": call_bid,
        "call_ask": call_ask,
        "put_bid": put_bid,
        "put_ask": put_ask,
        "call_last": call_last,
        "put_last": put_last,
        "straddle_premium": straddle_premium,
        "expected_move_dollars": expected_move_dollars,
        "expected_move_percent": expected_move_percent,
        "daily_implied_move": daily_implied_move,
        "call_open_interest": to_float(call_contract.get("open_interest")),
        "put_open_interest": to_float(put_contract.get("open_interest")),
    }


def round_to_increment(value: float, increment: float, rounding_mode: str) -> float:
    if increment <= 0:
        return value

    scaled = value / increment
    if rounding_mode == "up":
        rounded = math.ceil(scaled)
    elif rounding_mode == "down":
        rounded = math.floor(scaled)
    else:
        rounded = round(scaled)

    return max(0.0, rounded * increment)


def get_dte_ruleset(actual_dte: int) -> Dict[str, Any]:
    for ruleset in DTE_RULESETS:
        if ruleset["min_dte"] <= actual_dte <= ruleset["max_dte"]:
            return ruleset
    return DTE_RULESETS[-1]


def get_rounding_increment_default(spot_price: float) -> float:
    if spot_price < 25:
        return 0.05
    if spot_price < 100:
        return 0.10
    if spot_price < 250:
        return 0.25
    if spot_price < 500:
        return 0.50
    return 1.00


def get_profile_for_trade_intent(trade_intent: str) -> str:
    if trade_intent == "fast_tactical":
        return "Fast"
    if trade_intent == "slow_positional":
        return "Slow"
    return "Medium"


def get_recommended_settings(actual_dte: int, spot_price: float, trade_intent: str) -> Dict[str, Any]:
    ruleset = get_dte_ruleset(actual_dte)
    highlighted_profile = get_profile_for_trade_intent(trade_intent)
    return {
        "ruleset": ruleset,
        "renko_method_label": METHOD_LABEL_LOOKUP[ruleset["method"]],
        "highlighted_profile": highlighted_profile,
        "fast_pct": ruleset["fast_pct"],
        "medium_pct": ruleset["medium_pct"],
        "slow_pct": ruleset["slow_pct"],
        "term_reference_dte": ruleset["term_reference_dte"],
        "term_alpha": ruleset["term_alpha"],
        "rounding_increment": get_rounding_increment_default(spot_price),
        "rounding_mode_label": "Nearest",
        "minimum_block": 0.0,
    }


def apply_recommended_settings(settings: Dict[str, Any]) -> None:
    st.session_state["renko_method_label"] = settings["renko_method_label"]
    st.session_state["highlighted_profile"] = settings["highlighted_profile"]
    st.session_state["fast_pct"] = settings["fast_pct"]
    st.session_state["medium_pct"] = settings["medium_pct"]
    st.session_state["slow_pct"] = settings["slow_pct"]
    st.session_state["term_reference_dte"] = settings["term_reference_dte"]
    st.session_state["term_alpha"] = settings["term_alpha"]
    st.session_state["rounding_increment"] = settings["rounding_increment"]
    st.session_state["rounding_mode_label"] = settings["rounding_mode_label"]
    st.session_state["minimum_block"] = settings["minimum_block"]


def classify_bricks_per_day(value: Optional[float]) -> Tuple[str, str]:
    if value is None or value <= 0:
        return "N/A", "No usable block value."
    if value > 12:
        return "Too noisy", "Likely too fine for most users. Expect churn and over-trading."
    if value >= 8:
        return "Fast", "Aggressive and responsive. Suitable for tactical entries and short holds."
    if value >= 4:
        return "Balanced", "Good default operating zone for most users."
    if value >= 2:
        return "Slow", "Cleaner trend structure with fewer turns."
    return "Too slow", "Probably too coarse. You may miss meaningful structure changes."


def calculate_renko_block_plan(
    premium: float,
    actual_dte: int,
    spot_price: float,
    fast_pct: float,
    medium_pct: float,
    slow_pct: float,
    method: str,
    rounding_increment: float,
    rounding_mode: str,
    minimum_block: float,
    term_reference_dte: int,
    term_alpha: float,
) -> Dict[str, Any]:
    safe_dte = max(1, actual_dte)
    daily_implied_move = premium / math.sqrt(safe_dte)

    if method == "daily_implied_move":
        base_amount = daily_implied_move
        base_label = "Daily implied move"
        method_note = "Uses the expiry-level expected move, normalised by square-root-of-time into a one-day proxy."
        term_multiplier = 1.0
    elif method == "term_adjusted_daily":
        reference = max(1, term_reference_dte)
        term_multiplier = (safe_dte / reference) ** term_alpha
        base_amount = daily_implied_move * term_multiplier
        base_label = "Term-adjusted daily implied move"
        method_note = (
            "Starts from the daily implied move, then expands it modestly for longer-dated structures. "
            "This is cleaner than jumping straight back to total premium."
        )
    elif method == "premium_fraction":
        base_amount = premium
        base_label = "Total straddle premium"
        method_note = (
            "Uses the full expiry-level premium as the sizing base. This deliberately produces larger blocks for longer-dated trades, "
            "but it is a regime choice rather than a mathematically clean daily volatility normalisation."
        )
        term_multiplier = math.sqrt(safe_dte)
    else:
        raise ValueError(f"Unsupported renko method: {method}")

    profile_map = {
        "Fast": fast_pct / 100.0,
        "Medium": medium_pct / 100.0,
        "Slow": slow_pct / 100.0,
    }

    rows: List[Dict[str, Any]] = []
    for profile_name, profile_fraction in profile_map.items():
        raw_block = base_amount * profile_fraction
        floored_block = max(minimum_block, raw_block)
        final_block = round_to_increment(floored_block, rounding_increment, rounding_mode)
        expected_bricks_per_day = None
        if final_block > 0:
            expected_bricks_per_day = daily_implied_move / final_block
        quality_label, quality_note = classify_bricks_per_day(expected_bricks_per_day)
        final_block_pct_of_spot = (final_block / spot_price) * 100.0 if spot_price > 0 else None

        rows.append(
            {
                "Profile": profile_name,
                "Pct of Base": f"{profile_fraction * 100:.1f}%",
                "Raw Block": raw_block,
                "After Floor": floored_block,
                "Final Block": final_block,
                "Expected Bricks/Day": expected_bricks_per_day,
                "Quality": quality_label,
                "Quality Note": quality_note,
                "Block % of Spot": final_block_pct_of_spot,
            }
        )

    return {
        "safe_dte": safe_dte,
        "daily_implied_move": daily_implied_move,
        "base_amount": base_amount,
        "base_label": base_label,
        "method_note": method_note,
        "term_multiplier": term_multiplier,
        "rows": rows,
    }


def fmt_money(value: Optional[float]) -> str:
    if value is None:
        return "N/A"
    return f"${value:,.2f}"


def fmt_pct(value: Optional[float]) -> str:
    if value is None:
        return "N/A"
    return f"{value:,.2f}%"


def fmt_number(value: Optional[float], decimals: int = 2) -> str:
    if value is None:
        return "N/A"
    return f"{value:,.{decimals}f}"


def build_rules_table_rows() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for ruleset in DTE_RULESETS:
        rows.append(
            {
                "DTE Range": f"{ruleset['min_dte']}-{ruleset['max_dte']}",
                "Regime": ruleset["regime"],
                "Method": METHOD_LABEL_LOOKUP[ruleset["method"]],
                "Fast": f"{ruleset['fast_pct']}%",
                "Medium": f"{ruleset['medium_pct']}%",
                "Slow": f"{ruleset['slow_pct']}%",
                "Reference DTE": ruleset["term_reference_dte"],
                "Alpha": f"{ruleset['term_alpha']:.2f}",
                "Rule": ruleset["note"],
            }
        )
    return rows


def main() -> None:
    st.set_page_config(page_title="Alpaca Straddle Expected Move + Renko Block Sizer", layout="wide")
    st.title("Alpaca Straddle Expected Move + Renko Block Sizer")
    st.caption(
        "Prices the ATM straddle for a chosen expiry, converts it into an expected move, then layers a rules-based Renko block-sizing model on top."
    )

    with st.sidebar:
        st.header("Core Inputs")
        target_dte = st.number_input("Target DTE", min_value=0, max_value=365, value=16, step=1)
        st.markdown(
            "The app finds the nearest listed expiry to this target and then uses the ATM call + ATM put premium."
        )

        st.header("Trade Intent")
        trade_intent_label = st.selectbox(
            "How are you trying to use the chart?",
            options=list(TRADE_INTENT_OPTIONS.keys()),
            key="trade_intent_label",
        )
        trade_intent = TRADE_INTENT_OPTIONS[trade_intent_label]

        st.header("Renko Block Sizing")
        renko_method_label = st.selectbox(
            "Block sizing base",
            options=list(RENKO_METHOD_OPTIONS.keys()),
            key="renko_method_label",
        )
        renko_method = RENKO_METHOD_OPTIONS[renko_method_label]

        st.selectbox("Highlight profile", options=["Fast", "Medium", "Slow"], key="highlighted_profile")
        highlighted_profile = st.session_state["highlighted_profile"]

        st.slider("Fast % of base", min_value=1, max_value=100, step=1, key="fast_pct")
        st.slider("Medium % of base", min_value=1, max_value=100, step=1, key="medium_pct")
        st.slider("Slow % of base", min_value=1, max_value=100, step=1, key="slow_pct")

        st.selectbox(
            "Round block to nearest increment",
            options=[0.01, 0.05, 0.10, 0.25, 0.50, 1.00],
            key="rounding_increment",
            format_func=lambda x: f"${x:.2f}",
        )
        st.selectbox("Rounding mode", options=list(ROUNDING_MODE_OPTIONS.keys()), key="rounding_mode_label")
        rounding_mode = ROUNDING_MODE_OPTIONS[st.session_state["rounding_mode_label"]]

        st.number_input(
            "Minimum block size floor",
            min_value=0.0,
            max_value=1000.0,
            step=0.05,
            format="%.2f",
            key="minimum_block",
        )

        if renko_method == "term_adjusted_daily":
            st.number_input(
                "Reference DTE",
                min_value=1,
                max_value=365,
                step=1,
                key="term_reference_dte",
            )
            st.slider(
                "Term expansion strength",
                min_value=0.0,
                max_value=0.50,
                step=0.05,
                key="term_alpha",
            )

        if st.button("Refresh symbol universe"):
            load_options_enabled_assets.clear()
            st.success("Symbol cache cleared. The next load will pull a fresh options-enabled universe.")

    try:
        assets = load_options_enabled_assets()
    except Exception as exc:
        st.error(str(exc))
        st.stop()

    if not assets:
        st.error("No options-enabled assets were returned from Alpaca.")
        st.stop()

    default_index = next((i for i, asset in enumerate(assets) if asset["symbol"] == "NVDA"), 0)

    selected_asset = st.selectbox(
        "Select stock / ETF",
        options=assets,
        index=default_index,
        format_func=lambda asset: f"{asset['symbol']} — {asset['name']}",
    )
    symbol = selected_asset["symbol"]

    try:
        result = calculate_expected_move(symbol, int(target_dte))
    except Exception as exc:
        st.error(str(exc))
        st.stop()

    recommended_settings = get_recommended_settings(result["actual_dte"], result["spot_price"], trade_intent)
    current_ruleset = recommended_settings["ruleset"]

    renko_plan = calculate_renko_block_plan(
        premium=result["straddle_premium"],
        actual_dte=result["actual_dte"],
        spot_price=result["spot_price"],
        fast_pct=float(st.session_state["fast_pct"]),
        medium_pct=float(st.session_state["medium_pct"]),
        slow_pct=float(st.session_state["slow_pct"]),
        method=renko_method,
        rounding_increment=float(st.session_state["rounding_increment"]),
        rounding_mode=rounding_mode,
        minimum_block=float(st.session_state["minimum_block"]),
        term_reference_dte=int(st.session_state["term_reference_dte"]),
        term_alpha=float(st.session_state["term_alpha"]),
    )

    highlighted_row = next(row for row in renko_plan["rows"] if row["Profile"] == highlighted_profile)
    tabs = st.tabs(["Calculator", "Rules & Guide"])

    with tabs[0]:
        top1, top2, top3, top4 = st.columns(4)
        top1.metric("Spot Price", fmt_money(result["spot_price"]))
        top2.metric("ATM Strike", fmt_money(result["atm_strike"]))
        top3.metric("Expected Move (+/- $)", fmt_money(result["expected_move_dollars"]))
        top4.metric("Expected Move (+/- %)", fmt_pct(result["expected_move_percent"]))

        second1, second2, second3, second4 = st.columns(4)
        second1.metric("Target DTE", str(result["target_dte"]))
        second2.metric("Chosen Expiry", result["expiry"])
        second3.metric("Actual DTE", str(result["actual_dte"]))
        second4.metric("ATM Straddle Premium", fmt_money(result["straddle_premium"]))

        st.markdown("### Suggested starting setup")
        rec1, rec2, rec3, rec4 = st.columns(4)
        rec1.metric("DTE Regime", current_ruleset["regime"])
        rec2.metric("Suggested Method", METHOD_LABEL_LOOKUP[current_ruleset["method"]])
        rec3.metric(
            "Suggested Profiles",
            f"{current_ruleset['fast_pct']} / {current_ruleset['medium_pct']} / {current_ruleset['slow_pct']}%",
        )
        rec4.metric("Suggested Highlight", recommended_settings["highlighted_profile"])

        st.info(
            f"Rule note: {current_ruleset['note']} For {trade_intent_label.lower()}, start with the {recommended_settings['highlighted_profile'].lower()} profile."
        )

        st.button(
            "Apply suggested settings for this symbol / DTE",
            on_click=apply_recommended_settings,
            args=(recommended_settings,),
            help="Loads the suggested method, profile buckets, and rounding defaults into the sidebar controls.",
        )

        st.markdown("### Renko block output")
        r1, r2, r3, r4 = st.columns(4)
        r1.metric("Daily Implied Move", fmt_money(renko_plan["daily_implied_move"]))
        r2.metric("Sizing Base", fmt_money(renko_plan["base_amount"]))
        r3.metric(f"{highlighted_profile} Block", fmt_money(highlighted_row["Final Block"]))
        r4.metric("Base Method", renko_plan["base_label"])

        q1, q2, q3, q4 = st.columns(4)
        q1.metric("Expected Bricks / Day", fmt_number(highlighted_row["Expected Bricks/Day"], 2))
        q2.metric("Profile Quality", highlighted_row["Quality"])
        q3.metric("Block % of Spot", fmt_pct(highlighted_row["Block % of Spot"]))
        q4.metric("Rounding Increment", f"${float(st.session_state['rounding_increment']):.2f}")

        st.info(
            f"{symbol}: current pricing implies roughly +/- {fmt_money(result['expected_move_dollars'])} into expiry. "
            f"Using the selected method, the highlighted {highlighted_profile.lower()} profile block size is {fmt_money(highlighted_row['Final Block'])}, "
            f"which implies about {fmt_number(highlighted_row['Expected Bricks/Day'], 2)} bricks per day."
        )

        st.markdown("### Renko profiles")
        renko_rows_for_display = [
            {
                "Profile": row["Profile"],
                "Pct of Base": row["Pct of Base"],
                "Raw Block": fmt_money(row["Raw Block"]),
                "After Floor": fmt_money(row["After Floor"]),
                "Final Block": fmt_money(row["Final Block"]),
                "Expected Bricks/Day": fmt_number(row["Expected Bricks/Day"], 2),
                "Quality": row["Quality"],
                "Block % of Spot": fmt_pct(row["Block % of Spot"]),
            }
            for row in renko_plan["rows"]
        ]
        st.dataframe(renko_rows_for_display, use_container_width=True, hide_index=True)

        st.markdown("### Current contract detail")
        detail_rows = [
            {
                "Leg": "Call",
                "Contract": result["call_symbol"],
                "Price Used": fmt_money(result["call_price"]),
                "Source": result["call_price_source"],
                "Bid": fmt_money(result["call_bid"]),
                "Ask": fmt_money(result["call_ask"]),
                "Last": fmt_money(result["call_last"]),
                "Open Interest": int(result["call_open_interest"]) if result["call_open_interest"] is not None else "N/A",
            },
            {
                "Leg": "Put",
                "Contract": result["put_symbol"],
                "Price Used": fmt_money(result["put_price"]),
                "Source": result["put_price_source"],
                "Bid": fmt_money(result["put_bid"]),
                "Ask": fmt_money(result["put_ask"]),
                "Last": fmt_money(result["put_last"]),
                "Open Interest": int(result["put_open_interest"]) if result["put_open_interest"] is not None else "N/A",
            },
        ]
        st.dataframe(detail_rows, use_container_width=True, hide_index=True)

    with tabs[1]:
        st.markdown("### How to choose the final block size")
        st.markdown(
            """
1. **Start with the DTE regime**. Shorter-dated structures should usually begin with **Daily implied move**. Longer-dated structures should usually move to **Term-adjusted daily move** rather than jumping straight to the full premium.
2. **Let trade intent choose the profile**. Fast / tactical = **Fast**. Balanced swing = **Medium**. Slow / positional = **Slow**.
3. **Use expected bricks per day as the sanity check**. This is the practical rule that stops the tool becoming a random number generator.
4. **Reject block sizes that are too fine or too slow**. The app now labels that for you.
5. **Do not stack every knob at once**. If you want bigger blocks for longer DTE, first switch the method. Only then widen bucket percentages if the chart is still too noisy.
            """
        )

        st.markdown("### Operating-zone rules")
        operating_zone_rows = [
            {
                "Expected Bricks / Day": "> 12",
                "Label": "Too noisy",
                "What it means": "You will probably get churn, too many turns, and weak structure.",
            },
            {
                "Expected Bricks / Day": "8 - 12",
                "Label": "Fast",
                "What it means": "Aggressive. Good for tactical users, but not a default for everyone.",
            },
            {
                "Expected Bricks / Day": "4 - 8",
                "Label": "Balanced",
                "What it means": "This is the best general-purpose starting zone.",
            },
            {
                "Expected Bricks / Day": "2 - 4",
                "Label": "Slow",
                "What it means": "Cleaner trend structure. Useful for slower swings and longer holds.",
            },
            {
                "Expected Bricks / Day": "< 2",
                "Label": "Too slow",
                "What it means": "You may miss meaningful turns or end up with a dead chart.",
            },
        ]
        st.dataframe(operating_zone_rows, use_container_width=True, hide_index=True)

        st.markdown("### DTE rules table")
        st.dataframe(build_rules_table_rows(), use_container_width=True, hide_index=True)

        st.markdown("### Current recommendation for this symbol")
        current_rows = [
            {
                "Field": "Symbol",
                "Value": symbol,
            },
            {
                "Field": "Spot Price",
                "Value": fmt_money(result["spot_price"]),
            },
            {
                "Field": "Actual DTE",
                "Value": result["actual_dte"],
            },
            {
                "Field": "DTE Regime",
                "Value": current_ruleset["regime"],
            },
            {
                "Field": "Suggested Method",
                "Value": METHOD_LABEL_LOOKUP[current_ruleset["method"]],
            },
            {
                "Field": "Suggested Percentages",
                "Value": f"{current_ruleset['fast_pct']} / {current_ruleset['medium_pct']} / {current_ruleset['slow_pct']}%",
            },
            {
                "Field": "Suggested Highlight",
                "Value": recommended_settings["highlighted_profile"],
            },
            {
                "Field": "Suggested Rounding Increment",
                "Value": f"${recommended_settings['rounding_increment']:.2f}",
            },
            {
                "Field": "Rule Note",
                "Value": current_ruleset["note"],
            },
        ]
        st.dataframe(current_rows, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
