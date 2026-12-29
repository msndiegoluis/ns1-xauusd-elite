# test_send_signal_5tps.py
import json
import time
from pathlib import Path
from datetime import datetime, timezone
import firebase_admin
from firebase_admin import credentials, messaging

BASE_DIR = Path(__file__).resolve().parent

KEY_PATH = BASE_DIR / "xauusd-elite-e6c4df10f0f4.json"
TOPIC = "signals"

def send_test_signal():
    if not KEY_PATH.exists():
        print(f"Erro: Arquivo {KEY_PATH.name} não encontrado.")
        return

    cred = credentials.Certificate(str(KEY_PATH))
    app = firebase_admin.initialize_app(cred, name="test_signal_app_live")

    signal_id = f"XAUUSD_BUY_PRO_{int(time.time())}"

    # 1. Envia sinal de Abertura com 5 TPs e Score 96
    signal_payload = {
        'signal_id': signal_id,
        'asset': 'XAUUSD',
        'action': 'BUY',
        'entry_price': '3624.27',
        'take_profit': '3627.00 | 3632.00 | 3637.00 | 3642.00 | 3647.00',
        'stop_loss': '3610.00',
        'score': 96,
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'status': 'OPEN'
    }

    message = messaging.Message(
        data={
            'type': 'signal_open',
            'payload': json.dumps(signal_payload, ensure_ascii=False)
        },
        android=messaging.AndroidConfig(priority='high'),
        topic=TOPIC
    )

    print("1. Enviando novo sinal com 5 TPs e Score 96...")
    messaging.send(message, app=app)
    time.sleep(2)

    # 2. Simula TP1 e TP2 Atingidos (como na imagem)
    payload_tp = {
        'signal_id': signal_id,
        'asset': 'XAUUSD',
        'result': 'TP2 ATINGIDO',
        'closed_target': 'TP1, TP2',
        'profit_pips': '77.3',
        'profit_usd': '7.73',
        'profit_percent': '+0.77',
        'close_timestamp': datetime.now(timezone.utc).isoformat(),
        'timestamp': datetime.now(timezone.utc).isoformat()
    }

    message_tp = messaging.Message(
        data={
            'type': 'signal_close',
            'payload': json.dumps(payload_tp, ensure_ascii=False)
        },
        android=messaging.AndroidConfig(priority='high'),
        topic=TOPIC
    )

    print("2. Enviando atualização: TP1 & TP2 Filled!...")
    messaging.send(message_tp, app=app)
    print("✅ Teste completo enviado com sucesso!")

if __name__ == "__main__":
    send_test_signal()
