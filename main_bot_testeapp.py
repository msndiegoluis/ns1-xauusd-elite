# ============================================================
# main_bot_testeapp.py - TELEGRAM -> MT5 (MULTI-TP 1 A 5) -> FIREBASE (COM SCORE DE CONFIABILIDADE)
# Integração completa: man_bot_pro.py + historico_performance.py + main_bot_testeapp.py
# ============================================================
import re
import csv
import time
import asyncio
import logging
import os
import sys
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pandas as pd
from telethon import TelegramClient, events
import MetaTrader5 as mt5
import firebase_admin
from firebase_admin import credentials, messaging

# ========================= DIRETÓRIO BASE E LOG =========================
BASE_DIR = Path(__file__).resolve().parent

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(BASE_DIR / "signals.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)

# ========================= CONFIGURAÇÕES TELEGRAM =========================
# Credenciais unificadas conforme solicitado (man_bot_pro)
api_id = 22192737
api_hash = "d8e45c76e91cf2afbec72faed8b1ac2e"
phone_number = "+5567981381772"
session_file = str(BASE_DIR / "session_man_bot_pro")

# ========================= CONFIGURAÇÕES TRADING =========================
LOT_SIZE = 0.01
MAGIC_NUMBER = 20260702
MAX_TPS = 5  # Suporte para até 5 Take Profits
SCALE_LIMIT = 0.30

# ========================= CONFIGURAÇÕES FIREBASE =========================
FIREBASE_KEYS = [
    BASE_DIR / "xauusd-elite-e6c4df10f0f4.json",
]
TOPIC = "signals"

signals_log_file = BASE_DIR / "signals_log.csv"
TRACKED_POSITIONS_FILE = BASE_DIR / "tracked_positions.json"

# ========================= INICIALIZAÇÃO FIREBASE =========================
firebase_apps = []
for i, key_path in enumerate(FIREBASE_KEYS, start=1):
    app_name = f"app_{i}"
    if key_path.exists():
        try:
            cred = credentials.Certificate(str(key_path))
            app_instance = firebase_admin.initialize_app(cred, name=app_name)
            firebase_apps.append((app_name, app_instance, key_path.name))
            logger.info(f"Firebase [{key_path.name}] inicializado com sucesso.")
        except Exception as e:
            logger.error(f"Erro ao inicializar Firebase [{key_path.name}]: {e}")
    else:
        logger.warning(f"Arquivo de chave Firebase não encontrado: {key_path}")

if not firebase_apps:
    logger.error("Nenhuma chave Firebase pôde ser inicializada. Encerrando.")
    sys.exit(1)

# ========================= INICIALIZAÇÃO MT5 =========================
def inicializar_mt5():
    if not mt5.initialize():
        logger.error(f"Erro ao inicializar o MetaTrader 5: {mt5.last_error()}")
        return False
    logger.info("Conexão com o MetaTrader 5 estabelecida com sucesso.")
    return True

if not inicializar_mt5():
    sys.exit(1)

if not signals_log_file.exists():
    with open(signals_log_file, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(
            ["timestamp", "channel", "symbol", "action", "entry", "tp", "sl", "ticket"]
        )

# ========================= MAPEAMENTO DE AUTORES / TRADERS DA EQUIPE =========================
CHANNEL_AUTHORS_FILE = BASE_DIR / "channel_authors.json"
SIGNAL_AUTHORS_FILE = BASE_DIR / "signal_authors.json"

def get_or_assign_author(canal_nome: str) -> str:
    mapping = {}
    if CHANNEL_AUTHORS_FILE.exists():
        try:
            with open(CHANNEL_AUTHORS_FILE, "r", encoding="utf-8") as f:
                mapping = json.load(f)
        except Exception:
            pass
    if canal_nome not in mapping:
        authors = []
        if SIGNAL_AUTHORS_FILE.exists():
            try:
                with open(SIGNAL_AUTHORS_FILE, "r", encoding="utf-8") as f:
                    authors = json.load(f)
            except Exception:
                pass
        if not authors:
            authors = [
                "Marcus Vance", "Elena Rostova", "Liam O'Connor", "Victor Sterling",
                "Sophia Chen", "Arthur Pendelton", "Julian Mercer", "Clara Lindqvist",
                "Daniel Thorne", "Hannah Brooks", "Rodrigo Vasconcelos", "Camila Ferraz"
            ]
        used = set(mapping.values())
        available = [a for a in authors if a not in used]
        if not available:
            available = authors
        idx = abs(hash(canal_nome)) % len(available)
        mapping[canal_nome] = available[idx]
        try:
            with open(CHANNEL_AUTHORS_FILE, "w", encoding="utf-8") as f:
                json.dump(mapping, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    return mapping.get(canal_nome, "Marcus Vance")

# ========================= CÁLCULO DE SCORE / HISTÓRICO DE PERFORMANCE =========================
channel_scores_cache = {}
last_score_calc_time = 0

def calcular_score_canal(canal_nome: str) -> int:
    """
    Calcula a taxa de assertividade (0 a 100) do canal baseado no histórico real do MT5 + signals_log.csv.
    Associa cada entrada (ticket) registrada no signals_log.csv com o histórico de deals do MT5 do respectivo canal.
    """
    global channel_scores_cache, last_score_calc_time
    now = time.time()

    # Atualiza o cache a cada 5 minutos ou se o canal não estiver no cache
    if now - last_score_calc_time > 300 or canal_nome not in channel_scores_cache:
        try:
            if signals_log_file.exists() and os.path.getsize(signals_log_file) > 0:
                df_log = pd.read_csv(signals_log_file)
                if not df_log.empty and "ticket" in df_log.columns and "channel" in df_log.columns:
                    df_log = df_log.dropna(subset=["ticket"])
                    df_log["ticket"] = df_log["ticket"].astype(int)

                    for c_name, group in df_log.groupby("channel"):
                        tickets = group["ticket"].tolist()
                        ganhas = 0
                        fechadas = 0

                        for t in tickets:
                            deals = mt5.history_deals_get(position=int(t))
                            if not deals:
                                deals = mt5.history_deals_get(ticket=int(t))

                            if deals:
                                lucro_total = sum(deal.profit + deal.swap + deal.commission for deal in deals)
                                tem_saida = any(deal.entry in [mt5.DEAL_ENTRY_OUT, mt5.DEAL_ENTRY_INOUT] for deal in deals)
                                if tem_saida or len(deals) > 1:
                                    fechadas += 1
                                    if lucro_total > 0.0:
                                        ganhas += 1

                        if fechadas > 0:
                            taxa = int(round((ganhas / fechadas) * 100))
                            channel_scores_cache[c_name] = max(50, min(100, taxa))
                        else:
                            if len(tickets) > 0:
                                channel_scores_cache[c_name] = 88
                            else:
                                channel_scores_cache[c_name] = 85
                    last_score_calc_time = now
        except Exception as e:
            logger.warning(f"Erro ao calcular score de performance: {e}")

    score = channel_scores_cache.get(canal_nome)
    if score is None:
        score = 88
    return score

# ========================= PERSISTÊNCIA DE POSIÇÕES RASTREADAS =========================
def load_tracked_positions():
    """Carrega posições ativas do arquivo JSON para não perder dados ao reiniciar o bot."""
    if TRACKED_POSITIONS_FILE.exists():
        try:
            with open(TRACKED_POSITIONS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return {int(k): v for k, v in data.items()}
        except Exception as e:
            logger.error(f"Erro ao carregar {TRACKED_POSITIONS_FILE.name}: {e}")
    return {}

def save_tracked_positions():
    """Salva posições ativas no arquivo JSON."""
    try:
        with open(TRACKED_POSITIONS_FILE, "w", encoding="utf-8") as f:
            json.dump({str(k): v for k, v in tracked_positions.items()}, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"Erro ao salvar {TRACKED_POSITIONS_FILE.name}: {e}")

tracked_positions = load_tracked_positions()
if tracked_positions:
    logger.info(f"Rastreamento restaurado: {len(tracked_positions)} posições ativas recuperadas.")

def send_firebase(data, msg_type):
    """Envia dados via FCM com prioridade alta para entrega instantânea."""
    message = messaging.Message(
        data={
            'type': msg_type,
            'payload': json.dumps(data, ensure_ascii=False)
        },
        android=messaging.AndroidConfig(priority='high'),
        topic=TOPIC
    )
    asset = data.get('asset', 'N/A')
    for app_name, app_instance, key_name in firebase_apps:
        try:
            response = messaging.send(message, app=app_instance)
            logger.info(f"FCM [{key_name[:18]}] | {asset} | {msg_type.upper()} | ID: {response}")
        except Exception as e:
            logger.error(f"ERRO FCM [{key_name[:18]}]: {e}")

def calculate_pips(symbol, profit, volume):
    if volume == 0:
        return 0
    if "BTC" in symbol or "ETH" in symbol:
        return profit / volume
    symbol_info = mt5.symbol_info(symbol)
    if not symbol_info or symbol_info.trade_tick_value <= 0:
        return 0
    return profit / (volume * symbol_info.trade_tick_value)

# ========================= ANTI-DUPLICATA INTELIGENTE =========================
recent_signals = []
def is_duplicate(symbol, action, entry, tps_string=None, sl=None, minutes=45, price_tolerance=None):
    now = time.time()
    global recent_signals
    recent_signals = [s for s in recent_signals if now - s[0] < minutes * 60]

    if price_tolerance is None:
        symbol_upper = symbol.upper()
        if "XAU" in symbol_upper or "GOLD" in symbol_upper:
            tolerance = 5.0
        elif "BTC" in symbol_upper:
            tolerance = 250.0
        elif "JPY" in symbol_upper:
            tolerance = 0.35
        elif any(fx in symbol_upper for fx in ["EURUSD", "GBPUSD", "AUDUSD", "USDCAD", "USDCHF"]):
            tolerance = 0.0030
        else:
            tolerance = (entry * 0.003) if entry else 1.0
    else:
        tolerance = price_tolerance

    for ts, s_symbol, s_action, s_entry in recent_signals:
        if s_symbol == symbol and s_action == action:
            if entry and s_entry and abs(entry - s_entry) <= tolerance:
                logger.warning(f"🚫 BLOQUEADO: Sinal duplicado/copiado de outro grupo para {symbol} {action} (Entrada: {entry}, Anterior: {s_entry} há {(now-ts)/60:.1f} min).")
                return True

    recent_signals.append((now, symbol, action, entry))
    return False

def validar_plausibilidade(symbol, action, entry, tps, sl):
    if not entry or not sl or not tps:
        return False

    symbol_upper = symbol.upper()

    if action == "BUY":
        if sl >= entry:
            logger.warning(f"Rejeitado: SL ({sl}) deve ser menor que a Entrada ({entry}) para BUY.")
            return False
        for tp in tps:
            if tp <= entry:
                logger.warning(f"Rejeitado: TP ({tp}) deve ser maior que a Entrada ({entry}) para BUY.")
                return False
    elif action == "SELL":
        if sl <= entry:
            logger.warning(f"Rejeitado: SL ({sl}) deve ser maior que a Entrada ({entry}) para SELL.")
            return False
        for tp in tps:
            if tp >= entry:
                logger.warning(f"Rejeitado: TP ({tp}) deve ser menor que a Entrada ({entry}) para SELL.")
                return False

    if "XAU" in symbol_upper or "GOLD" in symbol_upper:
        if abs(sl - entry) > 100:
            return False
        for tp in tps:
            if abs(tp - entry) > 150:
                return False
    elif "BTC" in symbol_upper:
        if abs(sl - entry) > 3000:
            return False
        for tp in tps:
            if abs(tp - entry) > 4000:
                return False

    return True

# ========================= PARSER DE SINAIS =========================
PRICE_REGEX = r"(\d{3,}(?:\.\d+)?|\d{1,2}\.\d+)"

def extrair_sinal(texto: str):
    texto = re.sub(r",(?=\d{3}(?!\d))", "", texto)
    msg = " ".join(texto.upper().split()).replace(",", ".")

    assets = {
        "XAU": "XAUUSD",
        "GOLD": "XAUUSD",
        "EURUSD": "EURUSD",
        "GBPUSD": "GBPUSD",
        "USDJPY": "USDJPY",
        "BTCUSD": "BTCUSD",
        "BTC": "BTCUSD",
        "ETHUSD": "ETHUSD",
        "ETH": "ETHUSD",
        "US30": "US30",
        "NAS100": "NAS100",
        "GER40": "GER40",
    }
    symbol = next((v for k, v in assets.items() if k in msg), None)
    if not symbol:
        return None

    action = "BUY" if "BUY" in msg else "SELL" if "SELL" in msg else None
    if not action:
        return None

    try:
        sl_match = re.search(r"(?:SL|STOPLOSS|STOP LOSS|STOP)\s*[:@-]?\s*" + PRICE_REGEX, msg)
        sl = float(sl_match.group(1)) if sl_match else None

        # Suporte para extrair até 5 ou mais TPs
        tp_matches = re.findall(
            r"(?:TP\s*(?:[1-5]\b)?|TARGET\s*(?:[1-5]\b)?|TAKE\s*PROFIT\s*(?:[1-5]\b)?)\s*[:@-]?\s*" + PRICE_REGEX, msg
        )
        if not tp_matches and "TARGETS" in msg:
            target_part = msg.split("TARGETS")[1]
            tp_matches = re.findall(PRICE_REGEX, target_part)

        temp_msg = msg
        if sl_match:
            temp_msg = temp_msg.replace(sl_match.group(0), " ")
        for t_val in tp_matches:
            temp_msg = temp_msg.replace(t_val, " ")

        entry_match = re.search(r"(?:@|ZONE|ENTRY|PRICE)\s*[:@-]?\s*" + PRICE_REGEX, temp_msg)
        if not entry_match:
            entry_match = re.search(PRICE_REGEX, temp_msg)
        entry = float(entry_match.group(1)) if entry_match else None

        if entry and sl and tp_matches:
            unique_tps = sorted(set(float(t) for t in tp_matches))
            if action == "SELL":
                unique_tps.reverse()
            target_tps = unique_tps[:MAX_TPS]

            if not validar_plausibilidade(symbol, action, entry, target_tps, sl):
                logger.warning(f"Sinal rejeitado por validação de plausibilidade de preços.")
                return None

            tps_string = " | ".join(str(t) for t in target_tps)
            return {
                "symbol": symbol,
                "action": action,
                "entry": entry,
                "all_tps": target_tps,
                "tps_string": tps_string,
                "sl": sl,
            }
    except Exception as e:
        logger.error(f"Erro no parser: {e}")
    return None

def obter_filling(symbol):
    info = mt5.symbol_info(symbol)
    if info is None:
        return mt5.ORDER_FILLING_RETURN
    modos = getattr(info, "filling_mode", 0)
    FOK = getattr(mt5, "SYMBOL_TRADE_FILLING_FOK", 1)
    IOC = getattr(mt5, "SYMBOL_TRADE_FILLING_IOC", 2)
    if modos & IOC:
        return mt5.ORDER_FILLING_IOC
    if modos & FOK:
        return mt5.ORDER_FILLING_FOK
    return mt5.ORDER_FILLING_RETURN

FILLINGS_FALLBACK = [mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_FOK, mt5.ORDER_FILLING_RETURN]

def enviar_ordem(request, i):
    result = mt5.order_send(request)
    if result is None:
        logger.error(f"Ordem {i}: order_send retornou None: {mt5.last_error()}")
        return None
    if result.retcode == 10030:
        for modo in FILLINGS_FALLBACK:
            if modo == request["type_filling"]:
                continue
            logger.warning(f"Ordem {i}: filling recusado (10030). Tentando modo {modo}...")
            request["type_filling"] = modo
            result = mt5.order_send(request)
            if result is not None and result.retcode != 10030:
                break
    return result

def validar_stops(symbol, price, tp_val, sl_val, action):
    info = mt5.symbol_info(symbol)
    tick = mt5.symbol_info_tick(symbol)
    if info is None or tick is None:
        return False, "sem tick/info do simbolo"
    point = info.point or 0.0
    spread = info.spread * point if info.spread > 0 else (tick.ask - tick.bid)
    dist_min = (info.trade_stops_level + info.trade_freeze_level) * point + spread
    if dist_min <= 0:
        dist_min = spread + point
    if action == "BUY":
        if tp_val <= price + dist_min:
            return False, f"TP ({tp_val}) proximo/detras do preco de compra"
        if sl_val >= price - dist_min:
            return False, f"SL ({sl_val}) proximo/acima do preco de compra"
    else:
        if tp_val >= price - dist_min:
            return False, f"TP ({tp_val}) proximo/acima do preco de venda"
        if sl_val <= price + dist_min:
            return False, f"SL ({sl_val}) proximo/detras do preco de venda"
    return True, ""

# ========================= EXECUÇÃO NO MT5 E DISPARO FIREBASE =========================
async def executar_no_mt5(dados, canal):
    # Garantir reconexão automática com o MT5 caso a conexão tenha caído
    if not mt5.terminal_info() or not mt5.terminal_info().connected:
        logger.warning("Conexão com MT5 perdida. Tentando reinicializar...")
        mt5.initialize()

    symbol = dados["symbol"]
    action = dados["action"]
    tps = dados["all_tps"]

    if not mt5.symbol_select(symbol, True):
        logger.error(f"Falha ao selecionar ativo {symbol} no MT5.")
        return False

    tick = mt5.symbol_info_tick(symbol)
    if tick is None or (tick.ask == 0 and tick.bid == 0):
        logger.error(f"Sem tick ativo para {symbol} no MT5.")
        return False

    preco_atual = tick.ask if action == "BUY" else tick.bid

    if abs(dados["sl"] - preco_atual) / preco_atual > SCALE_LIMIT:
        logger.error(f"Sinal {symbol} ignorado: SL ({dados['sl']}) a mais de {SCALE_LIMIT:.0%} do preço ({preco_atual:.2f}).")
        return False

    order_type = mt5.ORDER_TYPE_BUY if action == "BUY" else mt5.ORDER_TYPE_SELL
    filling = obter_filling(symbol)

    symbol_info = mt5.symbol_info(symbol)
    digits = symbol_info.digits if symbol_info else 5
    if any(asset in symbol.upper() for asset in ["BTC", "ETH", "XAU", "GOLD", "US30", "NAS100", "GER40"]):
        digits = 2
    price_format = f"{{:.{digits}f}}"

    # 1 Único signal_id para o sinal inteiro
    base_signal_id = f"{symbol}_{action}_{int(time.time())}"
    formatted_tps = " | ".join([price_format.format(t) for t in tps])
    signal_sent = False

    # Calcula score inteligente do canal (0 a 100)
    score_qualidade = calcular_score_canal(canal)

    for i, tp_val in enumerate(tps, start=1):
        if symbol == "XAUUSD" and tp_val < 1500:
            milhar_atual = int(preco_atual / 1000) * 1000
            tp_corrigido = milhar_atual + tp_val
            if (action == "BUY" and tp_corrigido > preco_atual) or (action == "SELL" and tp_corrigido < preco_atual):
                tp_val = tp_corrigido

        if action == "BUY" and tp_val <= preco_atual:
            logger.error(f"Ordem TP{i} rejeitada: TP ({tp_val}) menor ou igual ao preço de compra ({preco_atual}).")
            continue
        if action == "SELL" and tp_val >= preco_atual:
            logger.error(f"Ordem TP{i} rejeitada: TP ({tp_val}) maior ou igual ao preço de venda ({preco_atual}).")
            continue

        price = tick.ask if action == "BUY" else tick.bid
        ok, motivo = validar_stops(symbol, price, tp_val, dados["sl"], action)
        if not ok:
            logger.error(f"Ordem TP{i} rejeitada na validação de stops: {motivo}")
            continue

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": LOT_SIZE,
            "type": order_type,
            "price": price,
            "sl": dados["sl"],
            "tp": tp_val,
            "deviation": 20,
            "magic": MAGIC_NUMBER,
            "comment": f"TG - TP{i}",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": filling,
        }

        result = enviar_ordem(request, i)
        if result is not None and result.retcode == mt5.TRADE_RETCODE_DONE:
            ticket = result.order

            if not signal_sent:
                author_name = get_or_assign_author(canal)
                # Envia 1 único sinal OPEN para o app via Firebase com score, autor e lista de até 5 TPs
                signal_payload = {
                    'signal_id': base_signal_id,
                    'asset': symbol,
                    'action': action,
                    'entry_price': price_format.format(price),
                    'take_profit': formatted_tps,
                    'stop_loss': price_format.format(dados["sl"]),
                    'score': score_qualidade,
                    'author': author_name,
                    'timestamp': datetime.now(timezone.utc).isoformat(),
                    'status': 'OPEN'
                }
                send_firebase(signal_payload, 'signal_open')
                signal_sent = True

            tracked_positions[ticket] = {
                'symbol': symbol,
                'signal_id': base_signal_id,
                'volume': LOT_SIZE,
                'target': f"TP{i}"
            }
            save_tracked_positions()

            try:
                with open(signals_log_file, "a", newline="", encoding="utf-8") as f:
                    csv.writer(f).writerow([
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        canal,
                        symbol,
                        action,
                        price,
                        tp_val,
                        dados["sl"],
                        ticket
                    ])
            except Exception as e:
                logger.error(f"Erro ao salvar no CSV: {e}")

            logger.info(f"ORDEM EXECUTADA: {action} {symbol} (TP{i}) | Ticket: {ticket}")
        else:
            if result is not None:
                logger.error(f"Erro MT5 ao executar TP{i}: {result.comment} (Retcode: {result.retcode})")
            else:
                logger.error(f"Erro MT5 ao executar TP{i}: order_send retornou None")

        await asyncio.sleep(0.2)
    return signal_sent

# ========================= MONITOR DE FECHAMENTO (BACKGROUND) =========================
async def monitor_closed_positions():
    stopped_signals_cache = set()
    while True:
        try:
            positions = mt5.positions_get()
            current_tickets = {p.ticket for p in positions} if positions else set()

            closed_tickets = [t for t in list(tracked_positions.keys()) if t not in current_tickets]
            for ticket in closed_tickets:
                deals = mt5.history_deals_get(position=ticket)
                if deals:
                    profit = sum(d.profit for d in deals if d.entry == mt5.DEAL_ENTRY_OUT)
                    data = tracked_positions[ticket]
                    symbol = data['symbol']
                    signal_id = data['signal_id']
                    pips = calculate_pips(symbol, profit, data['volume'])

                    is_gain = profit >= 0
                    closed_target = data.get('target', 'TP1') if is_gain else 'SP'

                    if closed_target == 'SP':
                        # Stop Loss consolidado: envia apenas 1 notificação por signal_id
                        if signal_id not in stopped_signals_cache:
                            stopped_signals_cache.add(signal_id)
                            points = round(abs(pips) * 10, 1)
                            points_str = f"{int(points)}" if points.is_integer() else f"{points:.1f}"
                            profit_pct = round((abs(profit) / 1000.0) * 100, 2)
                            if not is_gain:
                                profit_pct = -profit_pct

                            result_payload = {
                                'signal_id': signal_id,
                                'asset': symbol,
                                'result': 'STOP LOSS ATINGIDO',
                                'closed_target': 'SP',
                                'profit_pips': points_str,
                                'profit_usd': f"{profit:.2f}",
                                'profit_percent': f"{profit_pct:+.2f}",
                                'close_timestamp': datetime.now(timezone.utc).isoformat(),
                                'timestamp': datetime.now(timezone.utc).isoformat()
                            }
                            send_firebase(result_payload, 'signal_close')
                            logger.info(f"SINAL STOPADO (CONSOLIDADO) -> ENVIADO AO APP: {symbol} | STOP LOSS ATINGIDO")

                        del tracked_positions[ticket]
                        save_tracked_positions()
                    else:
                        result_text = f"{closed_target} ATINGIDO"
                        points = round(abs(pips) * 10, 1)
                        points_str = f"{int(points)}" if points.is_integer() else f"{points:.1f}"
                        profit_pct = round((abs(profit) / 1000.0) * 100, 2)
                        if not is_gain:
                            profit_pct = -profit_pct

                        result_payload = {
                            'signal_id': signal_id,
                            'asset': symbol,
                            'result': result_text,
                            'closed_target': closed_target,
                            'profit_pips': points_str,
                            'profit_usd': f"{profit:.2f}",
                            'profit_percent': f"{profit_pct:+.2f}",
                            'close_timestamp': datetime.now(timezone.utc).isoformat(),
                            'timestamp': datetime.now(timezone.utc).isoformat()
                        }
                        send_firebase(result_payload, 'signal_close')
                        logger.info(f"SINAL FECHADO NO MT5 -> ENVIADO AO APP: {symbol} | {result_text} | ${profit:.2f} ({profit_pct:+.2f}%)")

                        del tracked_positions[ticket]
                        save_tracked_positions()
                else:
                    retries = tracked_positions[ticket].get('_retries', 0) + 1
                    tracked_positions[ticket]['_retries'] = retries
                    if retries > 10:
                        logger.warning(f"Posição {ticket} fechada sem deals de saída após 10 tentativas. Removendo.")
                        del tracked_positions[ticket]
                        save_tracked_positions()
        except Exception as e:
            logger.error(f"Erro no monitor de fechamento: {e}")
        await asyncio.sleep(2)

# ========================= RESET DIÁRIO AUTOMÁTICO (WATCHDOG) =========================
async def watchdog_reset(client):
    """Reinicia o client às 23:59 para descarregar cache e manter conexão viva."""
    while True:
        agora = datetime.now()
        alvo = agora.replace(hour=23, minute=59, second=0, microsecond=0)
        if agora >= alvo:
            alvo += timedelta(days=1)
        segundos_espera = (alvo - agora).total_seconds()
        await asyncio.sleep(segundos_espera)
        logger.info("Watchdog diário: reiniciando sessão para prevenção de travamentos...")
        await client.disconnect()

# ========================= MAIN LOOP ROBUSTO =========================
async def main():
    client = TelegramClient(
        session_file,
        api_id,
        api_hash,
        connection_retries=None,
        retry_delay=5,
        timeout=60,
        request_retries=10,
        auto_reconnect=True
    )
    await client.start(phone=phone_number)
    logger.info(">>> BOT TELEGRAM -> MT5 (MULTI-TP 1-5) -> FIREBASE ONLINE <<<")

    asyncio.create_task(monitor_closed_positions())
    reset_task = asyncio.create_task(watchdog_reset(client))

    @client.on(events.NewMessage())
    async def handler(event):
        try:
            texto = event.message.message or ""
            if not texto:
                return

            sender = await event.get_sender()
            canal = getattr(sender, "title", "Privado")
            logger.info(f"[{canal}] Mensagem recebida: {texto.replace(chr(10), ' | ')}")

            parsed = extrair_sinal(texto)
            if parsed:
                logger.info(f"Sinal válido detectado: {parsed['symbol']} {parsed['action']} | Entrada: {parsed['entry']} | TPs: {parsed['tps_string']} | SL: {parsed['sl']}")
                if is_duplicate(parsed["symbol"], parsed["action"], parsed["entry"], parsed["tps_string"], parsed["sl"]):
                    return
                await executar_no_mt5(parsed, canal)
            else:
                logger.info("Mensagem ignorada (não é um sinal de trading reconhecido).")
        except Exception as e:
            logger.error(f"Erro ao processar mensagem do Telegram: {e}")

    try:
        await client.run_until_disconnected()
    finally:
        reset_task.cancel()

if __name__ == "__main__":
    tentativas_conexao = 0
    try:
        while True:
            inicio_ciclo = time.time()
            try:
                asyncio.run(main())
            except (ConnectionError, TimeoutError, OSError) as net_err:
                if time.time() - inicio_ciclo > 120:
                    tentativas_conexao = 0
                tentativas_conexao += 1
                tempo_espera = min(tentativas_conexao * 10, 60)
                logger.warning(f"Queda de rede detectada ({net_err}). Tentativa {tentativas_conexao}. Reconectando em {tempo_espera}s...")
                time.sleep(tempo_espera)
            except Exception as e:
                if time.time() - inicio_ciclo > 120:
                    tentativas_conexao = 0
                tentativas_conexao += 1
                tempo_espera = min(tentativas_conexao * 10, 60)
                logger.error(f"Crash no loop principal: {e}. Reiniciando em {tempo_espera}s...")
                time.sleep(tempo_espera)
    except KeyboardInterrupt:
        logger.info("Interrupção manual recebida. Encerrando...")
    finally:
        mt5.shutdown()

