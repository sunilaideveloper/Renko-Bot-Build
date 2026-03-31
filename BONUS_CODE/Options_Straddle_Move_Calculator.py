import os
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import requests
import streamlit as st


DEFAULT_TRADING_BASE_URL = os.getenv("APCA_API_BASE_URL", "https://paper-api.alpaca.markets")
DEFAULT_DATA_BASE_URL = os.getenv("APCA_API_DATA_URL", "https://data.alpaca.markets")
REQUEST_TIMEOUT = 20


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



def parse_option_quote_mid(quote_obj: Optional[Dict[str, Any]]) -> Optional[float]:
    if not quote_obj:
        return None
    return mid_from_bid_ask(
        quote_obj.get("bp") or quote_obj.get("bid_price"),
        quote_obj.get("ap") or quote_obj.get("ask_price"),
    )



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
        "call_open_interest": to_float(call_contract.get("open_interest")),
        "put_open_interest": to_float(put_contract.get("open_interest")),
    }



def fmt_money(value: Optional[float]) -> str:
    if value is None:
        return "N/A"
    return f"${value:,.2f}"



def fmt_pct(value: Optional[float]) -> str:
    if value is None:
        return "N/A"
    return f"{value:,.2f}%"



def main() -> None:
    st.set_page_config(page_title="Alpaca Straddle Expected Move Calculator", layout="wide")
    st.title("Alpaca Straddle Expected Move Calculator")
    st.caption(
        "Uses the nearest listed expiry to your target DTE, then prices the ATM straddle and converts that premium into a +/- expected move."
    )

    with st.sidebar:
        st.header("Inputs")
        target_dte = st.number_input("Target DTE", min_value=0, max_value=365, value=30, step=1)
        st.markdown(
            "The app finds the nearest listed expiry to this target and then uses the ATM call + ATM put premium."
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

    default_index = next((i for i, asset in enumerate(assets) if asset["symbol"] == "SPY"), 0)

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

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Spot Price", fmt_money(result["spot_price"]))
    c2.metric("ATM Strike", fmt_money(result["atm_strike"]))
    c3.metric("Expected Move (+/- $)", fmt_money(result["expected_move_dollars"]))
    c4.metric("Expected Move (+/- %)", fmt_pct(result["expected_move_percent"]))

    d1, d2, d3, d4 = st.columns(4)
    d1.metric("Target DTE", str(result["target_dte"]))
    d2.metric("Chosen Expiry", result["expiry"])
    d3.metric("Actual DTE", str(result["actual_dte"]))
    d4.metric("ATM Straddle Premium", fmt_money(result["straddle_premium"]))

    st.markdown("### Contract Detail")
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

    st.markdown("### Interpretation")
    st.info(
        f"Based on the selected ATM straddle, {symbol} is implying roughly a +/- {fmt_money(result['expected_move_dollars'])} "
        f"move, which is about +/- {fmt_pct(result['expected_move_percent'])}, into the chosen expiry."
    )

    with st.expander("Method / caveats"):
        st.markdown(
            """
- The app uses the nearest listed expiry to your selected target DTE.
- It then chooses the nearest common strike with both a call and a put available.
- Preferred pricing is the latest bid/ask midpoint.
- If a live quote midpoint is unavailable, it falls back to latest trade, then previous close.
- This is a market-implied move estimate, not a directional forecast.
- Real-time quality depends on your Alpaca market-data entitlement.
            """
        )


if __name__ == "__main__":
    main()