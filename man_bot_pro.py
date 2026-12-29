# ============================================================
# man_bot_pro.py - Versão Multi-TP Direto no MT5 2026
# ROBO DE SINAIS TELEGRAM -> METATRADER 5 (MULTIPLAS ORDENS)
# [CORRIGIDO] Resiliência aprimorada para conexões via satélite
# ============================================================
import re
import csv
import time
import asyncio
import logging
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from telethon import TelegramClient, events
import MetaTrader5 as mt5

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

# ========================= CONFIGURACOES =========================
api_id = 22192737
api_hash = "d8e45c76e91cf2afbec72faed8b1ac2e"
phone_number = "+5567981381772"

# SESSAO EXCLUSIVA PARA EVITAR TRAVAMENTO DO SQLITE (database is locked)
session_file = str(BASE_DIR / "session_man_bot_pro")

LOT_SIZE = 0.01
MAGIC_NUMBER = 20260702
MAX_TPS = 7
SCALE_LIMIT = 0.30
signals_log_file = BASE_DIR / "signals_log.csv"

# ========================= INICIALIZACAO MT5 =========================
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

# ========================= ANTI-DUPLICATA INTELIGENTE =========================
recent_signals = []
def is_duplicate(symbol, action, entry, tps_string=None, sl=None, minutes=30, price_tolerance=None):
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
                logger.warning(
                    f"🚫 BLOQUEADO: Sinal duplicado/copiado para {symbol} {action} "
                    f"(Entrada: {entry}, Anterior: {s_entry} há {(now-ts)/60:.1f} min)."
                )
                return True

    recent_signals.append((now, symbol, action, entry))
    return False

# ========================= VALIDACAO DE COERENCIA =========================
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
            logger.warning(f"Rejeitado: SL ({sl}) muito distante da entrada ({entry}) para Ouro.")
            return False
        for tp in tps:
            if abs(tp - entry) > 150:
                logger.warning(f"Rejeitado: TP ({tp}) muito distante da entrada ({entry}) para Ouro.")
                return False
    elif "BTC" in symbol_upper:
        if abs(sl - entry) > 3000 or any(abs(tp - entry) > 3500 for tp in tps):
            return False
    elif "JPY" in symbol_upper:
        if abs(sl - entry) > 3.0 or any(abs(tp - entry) > 5.0 for tp in tps):
            return False
    elif any(fx in symbol_upper for fx in ["EURUSD", "GBPUSD", "AUDUSD", "USDCAD", "USDCHF"]):
        if abs(sl - entry) > 0.02000 or any(abs(tp - entry) > 0.03000 for tp in tps):
            return False

    return True

# ========================= PARSER DE SINAIS =========================
# Suporta números inteiros e decimais (ex: 4137.00, 4137, 1.0850, 154.20)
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

        # [1-7]\b garante captura de até 7 TPs sem comer o 1º dígito de preços como 154.80
        tp_matches = re.findall(
            r"(?:TP\s*(?:[1-7]\b)?|TARGET\s*(?:[1-7]\b)?|TAKE\s*PROFIT\s*(?:[1-7]\b)?)\s*[:@-]?\s*" + PRICE_REGEX, msg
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
                logger.warning("Sinal rejeitado por validação de plausibilidade de preços.")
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

# ========================= AVISO LIMITADO =========================
_ultimo_aviso_sem_tick = {}
def avisar_sem_tick(symbol, intervalo=3600):
    agora = time.time()
    if agora - _ultimo_aviso_sem_tick.get(symbol, 0) > intervalo:
        _ultimo_aviso_sem_tick[symbol] = agora
        logger.error(f"Ativo {symbol} não encontrado ou sem ticks ativos no MT5.")

# ========================= FILLING DINAMICO =========================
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

# ========================= VALIDACAO DE STOPS =========================
def validar_stops(symbol, price, tp_val, sl_val, action):
    info = mt5.symbol_info(symbol)
    tick = mt5.symbol_info_tick(symbol)
    if info is None or tick is None:
        return False, "sem tick/info do símbolo"
    point = info.point or 0.0
    spread = info.spread * point if info.spread > 0 else (tick.ask - tick.bid)
    dist_min = (info.trade_stops_level + info.trade_freeze_level) * point + spread
    if dist_min <= 0:
        dist_min = spread + point
    if action == "BUY":
        if tp_val <= price + dist_min:
            return False, f"TP ({tp_val}) próximo/atrás do preço de compra"
        if sl_val >= price - dist_min:
            return False, f"SL ({sl_val}) próximo/acima do preço de compra"
    else:
        if tp_val >= price - dist_min:
            return False, f"TP ({tp_val}) próximo/acima do preço de venda"
        if sl_val <= price + dist_min:
            return False, f"SL ({sl_val}) próximo/atrás do preço de venda"
    return True, ""

# ========================= WATCHDOG E RESET DIARIO 00:00 =========================
async def watchdog_reset(client):
    while True:
        agora = datetime.now()
        proxima_meia_noite = agora.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        segundos_ate_reset = (proxima_meia_noite - agora).total_seconds()
        logger.info(f"Reset automático agendado para daqui {segundos_ate_reset:.0f} segundos (00:00).")

        tempo_decorrido = 0
        while tempo_decorrido < segundos_ate_reset:
            await asyncio.sleep(60)
            tempo_decorrido += 60
            if not client.is_connected():
                logger.warning("Watchdog detectou desconexão do Telegram. Tentando restabelecer...")
                try:
                    await client.connect()
                except Exception as e:
                    logger.warning(f"Watchdog falhou ao reconectar (tentará novamente): {e}")

        logger.info("Executando reinício automático diário (00:00) para limpar memória...")
        try:
            await client.disconnect()
        except Exception as e:
            logger.warning(f"Aviso ao desconectar Telegram: {e}")
        try:
            mt5.shutdown()
        except Exception as e:
            logger.warning(f"Aviso ao desligar MT5: {e}")

        logger.info("Reiniciando processo Python do zero...")
        os.execl(sys.executable, sys.executable, *sys.argv)

# ========================= EXECUCAO NO MT5 =========================
async def executar_no_mt5(dados, canal):
    symbol = dados["symbol"]
    action = dados["action"]
    tps = dados["all_tps"]

    if not mt5.symbol_select(symbol, True):
        avisar_sem_tick(symbol)
        return False

    tick = mt5.symbol_info_tick(symbol)
    if tick is None or (tick.ask == 0 and tick.bid == 0):
        avisar_sem_tick(symbol)
        return False

    preco_atual = tick.ask if action == "BUY" else tick.bid

    if abs(dados["sl"] - preco_atual) / preco_atual > SCALE_LIMIT:
        logger.error(
            f"Sinal {symbol} ignorado: SL ({dados['sl']}) a mais de {SCALE_LIMIT:.0%} "
            f"do preço ({preco_atual:.2f}). Provável sinal de outro ativo."
        )
        return False

    order_type = mt5.ORDER_TYPE_BUY if action == "BUY" else mt5.ORDER_TYPE_SELL
    filling = obter_filling(symbol)

    logger.info(f"Preparando para abrir {len(tps)} ordens para {symbol} {action} (Múltiplos TPs)...")

    for i, tp_val in enumerate(tps, start=1):
        if symbol == "XAUUSD" and tp_val < 1500:
            milhar_base = int(preco_atual / 1000) * 1000
            candidatos = [
                milhar_base + tp_val,
                milhar_base - 1000 + tp_val,
                milhar_base + 1000 + tp_val
            ]
            validos = [
                c for c in candidatos
                if (action == "BUY" and c > preco_atual) or (action == "SELL" and c < preco_atual)
            ]
            if validos:
                tp_corrigido = min(validos, key=lambda x: abs(x - preco_atual))
                logger.warning(f"TP{i} corrigido automaticamente de {tp_val} para {tp_corrigido} usando mercado ({preco_atual}).")
                tp_val = tp_corrigido
            else:
                logger.error(f"TP{i} inválido ({tp_val}). Ordem abortada.")
                continue

        if action == "BUY" and tp_val <= preco_atual:
            logger.error(f"Ordem {i} abortada: TP ({tp_val}) não pode ser <= preço de COMPRA ({preco_atual}).")
            continue
        if action == "SELL" and tp_val >= preco_atual:
            logger.error(f"Ordem {i} abortada: TP ({tp_val}) não pode ser >= preço de VENDA ({preco_atual}).")
            continue

        if abs(tp_val - preco_atual) / preco_atual > SCALE_LIMIT:
            logger.error(f"Ordem {i} abortada: TP ({tp_val}) a mais de {SCALE_LIMIT:.0%} do preço ({preco_atual:.2f}).")
            continue

        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            avisar_sem_tick(symbol)
            continue

        price = tick.ask if action == "BUY" else tick.bid

        ok, motivo = validar_stops(symbol, price, tp_val, dados["sl"], action)
        if not ok:
            logger.error(f"Ordem {i} abortada: {motivo}.")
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
            "comment": f"TG {canal[:10]} - TP{i}",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": filling,
        }

        result = enviar_ordem(request, i)
        if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
            if result is not None:
                logger.error(f"Erro na ordem {i} (Alvo: {tp_val}): {result.comment} (Código: {result.retcode})")
        else:
            logger.info(f"ORDEM {i} EXECUTADA: {action} {symbol} | Alvo TP{i}: {tp_val} | Ticket: {result.order}")
            try:
                with open(signals_log_file, "a", newline="", encoding="utf-8") as f:
                    csv.writer(f).writerow([
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        canal, symbol, action, price, tp_val, dados["sl"], result.order
                    ])
            except Exception as e:
                logger.error(f"Erro ao salvar no CSV: {e}")

        # Evita travar a thread de recepção de mensagens
        await asyncio.sleep(0.2)

    return True

# ========================= MAIN LOOP =========================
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
    logger.info(">>> BOT AUTÔMATO MT5 (MULTI-TP) ONLINE (Modo Robusto Satélite) <<<")

    reset_task = asyncio.create_task(watchdog_reset(client))

    @client.on(events.NewMessage())
    async def handler(event):
        try:
            texto = event.message.message or ""
            if not texto:
                return
            parsed = extrair_sinal(texto)
            if parsed:
                if is_duplicate(parsed["symbol"], parsed["action"], parsed["entry"], parsed["tps_string"], parsed["sl"]):
                    return
                sender = await event.get_sender()
                canal = getattr(sender, "title", "Privado")
                await executar_no_mt5(parsed, canal)
        except Exception as e:
            logger.error(f"Erro ao processar mensagem: {e}")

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
                logger.warning(f"Queda de conexão detectada ({net_err}). Tentativa {tentativas_conexao}. Reconectando em {tempo_espera}s...")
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
