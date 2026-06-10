"""
Mother Candle Scanner — Telegram Bot
Sends daily alerts when any stock/index is approaching a Mother Candle day.
Cycles: C1=42  C2=21  C3=63  → Mother every LCM=126 trading bars from anchor.
"""

import logging
import os
from datetime import datetime, timedelta
import pytz
import yfinance as yf
import pandas as pd
from telegram import Update, Bot
from telegram.ext import Application, CommandHandler, ContextTypes
from apscheduler.schedulers.asyncio import AsyncIOScheduler

# ─────────────────────────────────────────────────
#  CONFIG  — edit these
# ─────────────────────────────────────────────────
TELEGRAM_TOKEN  = os.getenv("TELEGRAM_TOKEN", "YOUR_BOT_TOKEN_HERE")
CHAT_ID         = os.getenv("CHAT_ID",        "YOUR_CHAT_ID_HERE")

# Scan time: 08:45 IST every weekday (before NSE opens at 09:15)
SCAN_HOUR       = 8
SCAN_MINUTE     = 45
TIMEZONE        = "Asia/Kolkata"

# Anchor date (same as your Pine Script)
ANCHOR_DATE     = datetime(2021, 10, 19)

# Cycle periods
C1 = 42
C2 = 21
C3 = 63
MOTHER_PERIOD   = 126   # LCM(42, 21, 63)
ALERT_BARS      = 2     # warn this many bars before Mother

# ─────────────────────────────────────────────────
#  WATCHLIST
#  Format: "Display Name" : "Yahoo Finance ticker"
#  NSE stocks use .NS suffix, indices use special tickers
# ─────────────────────────────────────────────────

WATCHLIST = {
    # ── NSE INDICES ──────────────────────────────
    "NIFTY 50"          : "^NSEI",
    "BANKNIFTY"         : "^NSEBANK",
    "SENSEX"            : "^BSESN",
    "FINNIFTY"          : "NIFTY_FIN_SERVICE.NS",
    "MIDCAP NIFTY"      : "^NSEMDCP50",
    "NIFTY IT"          : "^CNXIT",
    "NIFTY PHARMA"      : "^CNXPHARMA",
    "NIFTY AUTO"        : "^CNXAUTO",
    "NIFTY METAL"       : "^CNXMETAL",
    "NIFTY ENERGY"      : "^CNXENERGY",
    "NIFTY REALTY"      : "^CNXREALTY",
    "NIFTY FMCG"        : "^CNXFMCG",
    "INDIA VIX"         : "^INDIAVIX",

    # ── F&O STOCKS — BANKING & FINANCE ───────────
    "HDFCBANK"          : "HDFCBANK.NS",
    "ICICIBANK"         : "ICICIBANK.NS",
    "KOTAKBANK"         : "KOTAKBANK.NS",
    "AXISBANK"          : "AXISBANK.NS",
    "SBIN"              : "SBIN.NS",
    "BANKBARODA"        : "BANKBARODA.NS",
    "CANBK"             : "CANBK.NS",
    "PNB"               : "PNB.NS",
    "FEDERALBNK"        : "FEDERALBNK.NS",
    "IDFCFIRSTB"        : "IDFCFIRSTB.NS",
    "INDUSINDBK"        : "INDUSINDBK.NS",
    "RBLBANK"           : "RBLBANK.NS",
    "BAJFINANCE"        : "BAJFINANCE.NS",
    "BAJAJFINSV"        : "BAJAJFINSV.NS",
    "SBILIFE"           : "SBILIFE.NS",
    "HDFCLIFE"          : "HDFCLIFE.NS",
    "ICICIPRULI"        : "ICICIPRULI.NS",
    "ICICIGI"           : "ICICIGI.NS",
    "MUTHOOTFIN"        : "MUTHOOTFIN.NS",
    "CHOLAFIN"          : "CHOLAFIN.NS",
    "M&MFIN"            : "M&MFIN.NS",
    "RECLTD"            : "RECLTD.NS",
    "PFC"               : "PFC.NS",

    # ── F&O STOCKS — IT ──────────────────────────
    "TCS"               : "TCS.NS",
    "INFY"              : "INFY.NS",
    "WIPRO"             : "WIPRO.NS",
    "HCLTECH"           : "HCLTECH.NS",
    "TECHM"             : "TECHM.NS",
    "LTIM"              : "LTIM.NS",
    "MPHASIS"           : "MPHASIS.NS",
    "PERSISTENT"        : "PERSISTENT.NS",
    "COFORGE"           : "COFORGE.NS",
    "OFSS"              : "OFSS.NS",

    # ── F&O STOCKS — OIL & GAS ───────────────────
    "RELIANCE"          : "RELIANCE.NS",
    "ONGC"              : "ONGC.NS",
    "IOC"               : "IOC.NS",
    "BPCL"              : "BPCL.NS",
    "HPCL"              : "HPCL.NS",
    "GAIL"              : "GAIL.NS",
    "OIL"               : "OIL.NS",
    "MGL"               : "MGL.NS",
    "IGL"               : "IGL.NS",

    # ── F&O STOCKS — AUTO ────────────────────────
    "MARUTI"            : "MARUTI.NS",
    "TATAMOTORS"        : "TATAMOTORS.NS",
    "M&M"               : "M&M.NS",
    "BAJAJ-AUTO"        : "BAJAJ-AUTO.NS",
    "HEROMOTOCO"        : "HEROMOTOCO.NS",
    "EICHERMOT"         : "EICHERMOT.NS",
    "TVSMOTOR"          : "TVSMOTOR.NS",
    "ASHOKLEY"          : "ASHOKLEY.NS",
    "BHARATFORG"        : "BHARATFORG.NS",
    "MOTHERSON"         : "MOTHERSON.NS",
    "BOSCHLTD"          : "BOSCHLTD.NS",
    "APOLLOTYRE"        : "APOLLOTYRE.NS",
    "BALKRISIND"        : "BALKRISIND.NS",
    "EXIDEIND"          : "EXIDEIND.NS",

    # ── F&O STOCKS — PHARMA ──────────────────────
    "SUNPHARMA"         : "SUNPHARMA.NS",
    "DRREDDY"           : "DRREDDY.NS",
    "CIPLA"             : "CIPLA.NS",
    "DIVISLAB"          : "DIVISLAB.NS",
    "BIOCON"            : "BIOCON.NS",
    "AUROPHARMA"        : "AUROPHARMA.NS",
    "LUPIN"             : "LUPIN.NS",
    "TORNTPHARM"        : "TORNTPHARM.NS",
    "ALKEM"             : "ALKEM.NS",
    "IPCALAB"           : "IPCALAB.NS",

    # ── F&O STOCKS — METAL ───────────────────────
    "TATASTEEL"         : "TATASTEEL.NS",
    "JSWSTEEL"          : "JSWSTEEL.NS",
    "HINDALCO"          : "HINDALCO.NS",
    "VEDL"              : "VEDL.NS",
    "SAIL"              : "SAIL.NS",
    "NMDC"              : "NMDC.NS",
    "NATIONALUM"        : "NATIONALUM.NS",
    "JINDALSTEL"        : "JINDALSTEL.NS",
    "APLAPOLLO"         : "APLAPOLLO.NS",
    "RATNAMANI"         : "RATNAMANI.NS",

    # ── F&O STOCKS — INFRA & CAPITAL GOODS ───────
    "LT"                : "LT.NS",
    "NTPC"              : "NTPC.NS",
    "POWERGRID"         : "POWERGRID.NS",
    "ADANIPORTS"        : "ADANIPORTS.NS",
    "ADANIENT"          : "ADANIENT.NS",
    "ADANIGREEN"        : "ADANIGREEN.NS",
    "ADANIPOWER"        : "ADANIPOWER.NS",
    "SIEMENS"           : "SIEMENS.NS",
    "ABB"               : "ABB.NS",
    "BHEL"              : "BHEL.NS",
    "BEL"               : "BEL.NS",
    "HAL"               : "HAL.NS",
    "IRCTC"             : "IRCTC.NS",
    "IRFC"              : "IRFC.NS",
    "RVNL"              : "RVNL.NS",
    "CUMMINSIND"        : "CUMMINSIND.NS",
    "THERMAX"           : "THERMAX.NS",

    # ── F&O STOCKS — FMCG ────────────────────────
    "HINDUNILVR"        : "HINDUNILVR.NS",
    "ITC"               : "ITC.NS",
    "NESTLEIND"         : "NESTLEIND.NS",
    "BRITANNIA"         : "BRITANNIA.NS",
    "DABUR"             : "DABUR.NS",
    "MARICO"            : "MARICO.NS",
    "GODREJCP"          : "GODREJCP.NS",
    "COLPAL"            : "COLPAL.NS",
    "EMAMILTD"          : "EMAMILTD.NS",
    "VBL"               : "VBL.NS",
    "TATACONSUM"        : "TATACONSUM.NS",

    # ── F&O STOCKS — CEMENT ──────────────────────
    "ULTRACEMCO"        : "ULTRACEMCO.NS",
    "GRASIM"            : "GRASIM.NS",
    "AMBUJACEM"         : "AMBUJACEM.NS",
    "ACC"               : "ACC.NS",
    "SHREECEM"          : "SHREECEM.NS",
    "RAMCOCEM"          : "RAMCOCEM.NS",
    "JKCEMENT"          : "JKCEMENT.NS",
    "HEIDELBERG"        : "HEIDELBERG.NS",

    # ── F&O STOCKS — TELECOM & MEDIA ─────────────
    "BHARTIARTL"        : "BHARTIARTL.NS",
    "IDEA"              : "IDEA.NS",
    "ZEEL"              : "ZEEL.NS",
    "SUNTV"             : "SUNTV.NS",
    "PVRINOX"           : "PVRINOX.NS",

    # ── F&O STOCKS — REAL ESTATE ─────────────────
    "DLF"               : "DLF.NS",
    "GODREJPROP"        : "GODREJPROP.NS",
    "OBEROIRLTY"        : "OBEROIRLTY.NS",
    "PRESTIGE"          : "PRESTIGE.NS",
    "LODHA"             : "LODHA.NS",

    # ── F&O STOCKS — CONSUMER & RETAIL ───────────
    "TITAN"             : "TITAN.NS",
    "TRENT"             : "TRENT.NS",
    "DMART"             : "DMART.NS",
    "NYKAA"             : "NYKAA.NS",
    "ZOMATO"            : "ZOMATO.NS",
    "PAYTM"             : "PAYTM.NS",
    "POLICYBZR"         : "POLICYBZR.NS",
    "PAGEIND"           : "PAGEIND.NS",
    "ABFRL"             : "ABFRL.NS",

    # ── F&O STOCKS — CHEMICALS ───────────────────
    "PIDILITIND"        : "PIDILITIND.NS",
    "SRF"               : "SRF.NS",
    "DEEPAKNTR"         : "DEEPAKNTR.NS",
    "AARTIIND"          : "AARTIIND.NS",
    "NAVINFLUOR"        : "NAVINFLUOR.NS",
    "TATACHEM"          : "TATACHEM.NS",
    "GNFC"              : "GNFC.NS",

    # ── F&O STOCKS — MISC LARGE CAP ──────────────
    "ASIANPAINT"        : "ASIANPAINT.NS",
    "BERGEPAINT"        : "BERGEPAINT.NS",
    "HAVELLS"           : "HAVELLS.NS",
    "VOLTAS"            : "VOLTAS.NS",
    "WHIRLPOOL"         : "WHIRLPOOL.NS",
    "CROMPTON"          : "CROMPTON.NS",
    "Dixon"             : "DIXON.NS",
    "APOLLOHOSP"        : "APOLLOHOSP.NS",
    "FORTIS"            : "FORTIS.NS",
    "MAXHEALTH"         : "MAXHEALTH.NS",
    "LICI"              : "LICI.NS",
    "CGPOWER"           : "CGPOWER.NS",
    "TATAPOWER"         : "TATAPOWER.NS",
    "NHPC"              : "NHPC.NS",

    # ── GLOBAL COMMODITIES (MCX) ──────────────────
    "GOLD (XAUUSD)"     : "GC=F",
    "SILVER (XAGUSD)"   : "SI=F",
    "CRUDE OIL (WTI)"   : "CL=F",
    "BRENT CRUDE"       : "BZ=F",
    "NAT GAS (NG)"      : "NG=F",
    "COPPER"            : "HG=F",
    "ALUMINIUM"         : "ALI=F",
    "ZINC"              : "ZNC=F",

    # ── FOREX ─────────────────────────────────────
    "USDINR"            : "USDINR=X",
    "EURINR"            : "EURINR=X",
    "GBPINR"            : "GBPINR=X",
    "JPYINR"            : "JPYINR=X",
    "XAUUSD"            : "XAUUSD=X",
    "XAGUSD"            : "XAGUSD=X",

    # ── CRYPTO ────────────────────────────────────
    "BTCUSDT"           : "BTC-USD",
    "ETHUSDT"           : "ETH-USD",
    "BNBUSDT"           : "BNB-USD",
    "SOLUSDT"           : "SOL-USD",
    "XRPUSDT"           : "XRP-USD",
}

logging.basicConfig(
    format="%(asctime)s — %(levelname)s — %(message)s",
    level=logging.INFO
)
log = logging.getLogger(__name__)

IST = pytz.timezone(TIMEZONE)

# ─────────────────────────────────────────────────
#  CORE: count trading days from anchor to a date
# ─────────────────────────────────────────────────
def trading_days_since_anchor(symbol_ticker: str, anchor: datetime) -> int | None:
    """
    Download daily data for symbol and count bars from the anchor date to today.
    Returns None if data unavailable.
    """
    try:
        today = datetime.now(IST).date()
        # fetch from anchor - 5 days buffer to handle weekends/holidays
        start = anchor.date() - timedelta(days=5)
        df = yf.download(symbol_ticker, start=start, end=today + timedelta(days=1),
                         interval="1d", progress=False, auto_adjust=True)
        if df.empty:
            return None
        df.index = pd.to_datetime(df.index).tz_localize(None)
        anchor_ts = pd.Timestamp(anchor.date())
        # find first bar >= anchor
        df_from_anchor = df[df.index >= anchor_ts]
        if df_from_anchor.empty:
            return None
        # bar count = number of trading days from anchor up to but not including today
        today_ts = pd.Timestamp(today)
        bars = len(df_from_anchor[df_from_anchor.index < today_ts])
        return bars
    except Exception as e:
        log.warning(f"Failed to fetch {symbol_ticker}: {e}")
        return None

# ─────────────────────────────────────────────────
#  CORE: calculate cycle remainders
# ─────────────────────────────────────────────────
def cycle_remaining(bars: int, period: int) -> int:
    """Bars remaining until next cycle fire. 0 = fires today."""
    if bars <= 0:
        return period
    rem = bars % period
    return 0 if rem == 0 else period - rem

def get_status(r_mother: int) -> str:
    if r_mother == 0:
        return "MOTHER_NOW"
    elif r_mother == 1:
        return "IMMINENT"
    elif r_mother <= ALERT_BARS:
        return "SOON"
    elif r_mother <= 5:
        return "WATCH"
    else:
        return "CLEAR"

# ─────────────────────────────────────────────────
#  BUILD SCAN REPORT
# ─────────────────────────────────────────────────
def run_scan() -> str:
    now_ist = datetime.now(IST).strftime("%d %b %Y  %H:%M IST")
    results = {"MOTHER_NOW": [], "IMMINENT": [], "SOON": [], "WATCH": []}
    errors  = []
    total   = 0

    for name, ticker in WATCHLIST.items():
        total += 1
        bars = trading_days_since_anchor(ticker, ANCHOR_DATE)
        if bars is None:
            errors.append(name)
            continue
        r1  = cycle_remaining(bars, C1)
        r2  = cycle_remaining(bars, C2)
        r3  = cycle_remaining(bars, C3)
        r_m = cycle_remaining(bars, MOTHER_PERIOD)
        status = get_status(r_m)
        if status in results:
            line = f"  {name}  |  C1:{r1}d  C2:{r2}d  C3:{r3}d  |  🎯Mother:{r_m}d"
            results[status].append(line)

    lines = [
        f"🔍 *Mother Candle Scanner*",
        f"_{now_ist}_",
        f"Anchor: {ANCHOR_DATE.strftime('%d %b %Y')}  |  Alert: {ALERT_BARS} bars",
        f"Symbols scanned: {total - len(errors)}/{total}",
        "━━━━━━━━━━━━━━━━━━━━━━",
    ]

    if results["MOTHER_NOW"]:
        lines.append(f"🌟 *MOTHER CANDLE TODAY* ({len(results['MOTHER_NOW'])})")
        lines += results["MOTHER_NOW"]
        lines.append("")

    if results["IMMINENT"]:
        lines.append(f"🔴 *TOMORROW — 1 bar away* ({len(results['IMMINENT'])})")
        lines += results["IMMINENT"]
        lines.append("")

    if results["SOON"]:
        lines.append(f"🟠 *SOON — within {ALERT_BARS} bars* ({len(results['SOON'])})")
        lines += results["SOON"]
        lines.append("")

    if results["WATCH"]:
        lines.append(f"🔵 *WATCH — 3 to 5 bars* ({len(results['WATCH'])})")
        lines += results["WATCH"]
        lines.append("")

    if not any(results.values()):
        lines.append("✅ No Mother Candle alerts today. All clear.")
        lines.append("")

    lines.append("━━━━━━━━━━━━━━━━━━━━━━")
    if errors:
        lines.append(f"_⚠ Data unavailable: {', '.join(errors[:5])}{"..." if len(errors)>5 else ""}_")
    lines.append(f"_Total checked: {total - len(errors)} symbols_")

    return "\n".join(lines)

# ─────────────────────────────────────────────────
#  TELEGRAM COMMANDS
# ─────────────────────────────────────────────────
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    await update.message.reply_text(
        f"👋 *Mother Candle Scanner Bot*\n\n"
        f"Your Chat ID: `{chat_id}`\n\n"
        f"Commands:\n"
        f"/scan — run scan now\n"
        f"/next — show next Mother Candle dates\n"
        f"/watchlist — show all tracked symbols\n"
        f"/help — show this message\n\n"
        f"_Auto-scan runs every weekday at 08:45 IST_",
        parse_mode="Markdown"
    )

async def cmd_scan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔄 Scanning... please wait 15–30 seconds.")
    report = run_scan()
    await update.message.reply_text(report, parse_mode="Markdown")

async def cmd_next(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show next 6 Mother Candle dates from today (calendar estimate)."""
    today = datetime.now(IST).date()
    # approximate: 1 trading bar ≈ 1 calendar day excluding weekends
    # Use NIFTY to get exact count
    bars = trading_days_since_anchor("^NSEI", ANCHOR_DATE)
    if bars is None:
        await update.message.reply_text("❌ Could not fetch NIFTY data.")
        return

    r_m = cycle_remaining(bars, MOTHER_PERIOD)
    lines = ["📅 *Next Mother Candle dates (NIFTY / NSE)*\n"]
    cur_bars = bars
    for i in range(6):
        if i == 0:
            future_bars = cur_bars + r_m
        else:
            future_bars = cur_bars + r_m + MOTHER_PERIOD * i
        # estimate calendar date: add trading days to today
        td = future_bars - bars
        # rough estimate: multiply by 7/5 for calendar days
        cal_days = int(td * 1.4)
        est_date = today + timedelta(days=cal_days)
        tag = "← TODAY" if r_m == 0 and i == 0 else ""
        lines.append(f"  {i+1}. ~{est_date.strftime('%d %b %Y')}  ({td} trading days away) {tag}")

    lines.append(f"\n_Cycle period: {MOTHER_PERIOD} bars_")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

async def cmd_watchlist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lines = ["📋 *Watchlist*\n"]
    for name, ticker in WATCHLIST.items():
        lines.append(f"  • {name}  `{ticker}`")
    lines.append(f"\n_Total: {len(WATCHLIST)} symbols_")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cmd_start(update, context)

# ─────────────────────────────────────────────────
#  SCHEDULED DAILY SCAN
# ─────────────────────────────────────────────────
async def scheduled_scan(bot: Bot):
    today = datetime.now(IST)
    # skip weekends
    if today.weekday() >= 5:
        log.info("Weekend — skipping scan.")
        return
    log.info("Running scheduled scan...")
    report = run_scan()
    await bot.send_message(chat_id=CHAT_ID, text=report, parse_mode="Markdown")
    log.info("Scan sent.")

# ─────────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────────
def main():
    if TELEGRAM_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print("❌ Set TELEGRAM_TOKEN and CHAT_ID before running.")
        print("   See README.md for setup instructions.")
        return

    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start",     cmd_start))
    app.add_handler(CommandHandler("scan",      cmd_scan))
    app.add_handler(CommandHandler("next",      cmd_next))
    app.add_handler(CommandHandler("watchlist", cmd_watchlist))
    app.add_handler(CommandHandler("help",      cmd_help))

    # scheduler
    scheduler = AsyncIOScheduler(timezone=TIMEZONE)
    scheduler.add_job(
        scheduled_scan,
        trigger="cron",
        day_of_week="mon-fri",
        hour=SCAN_HOUR,
        minute=SCAN_MINUTE,
        args=[app.bot]
    )
    scheduler.start()

    log.info(f"Bot started. Daily scan at {SCAN_HOUR:02d}:{SCAN_MINUTE:02d} IST on weekdays.")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
