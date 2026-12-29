# test_close_tp1_tp2.py
import json
import time
from pathlib import Path
from datetime import datetime, timezone
import firebase_admin
from firebase_admin import credentials, messaging

BASE_DIR = Path(__file__).resolve().parent

KEY_PATH = BASE_DIR / "xauusd-elite-e6c4df10f0f4.json"
TOPIC = "signals"

def simulate_tp1_and_tp2_hit(signal_id):
    cred = credentials.Certificate(str(KEY_PATH))
    app = firebase_admin.initialize_app(cred, name="test_close_app")

    # 1. Simula TP1 Atingido
    payload_tp1 = {
        'signal_id': signal_id,
        'asset': 'XAUUSD',
        'result': 'TP1 ATINGIDO',
        'closed_target': 'TP1',
        'profit_pips': '27.3',
        'profit_usd': '2.73',
        'profit_percent': '+0.27',
        'close_timestamp': datetime.now(timezone.utc).isoformat(),
        'timestamp': datetime.now(timezone.utc).isoformat()
    }

    message_tp1 = messaging.Message(
        data={
            'type': 'signal_close',
            'payload': json.dumps(payload_tp1, ensure_ascii=False)
        },
        android=messaging.AndroidConfig(priority='high'),
        topic=TOPIC
    )
    print("Simulando TP1 Atingido...")
    messaging.send(message_tp1, app=app)
    time.sleep(2)

    # 2. Simula TP2 Atingido
    payload_tp2 = {
        'signal_id': signal_id,
        'asset': 'XAUUSD',
        'result': 'TP2 ATINGIDO',
        'closed_target': 'TP2',
        'profit_pips': '77.3',
        'profit_usd': '7.73',
        'profit_percent': '+0.77',
        'close_timestamp': datetime.now(timezone.utc).isoformat(),
        'timestamp': datetime.now(timezone.utc).isoformat()
    }

    message_tp2 = messaging.Message(
        data={
            'type': 'signal_close',
            'payload': json.dumps(payload_tp2, ensure_ascii=False)
        },
        android=messaging.AndroidConfig(priority='high'),
        topic=TOPIC
    )
    print("Simulando TP2 Atingido...")
    messaging.send(message_tp2, app=app)
    print("✅ TP1 e TP2 preenchidos com sucesso!")

if __name__ == "__main__":
    import sqlite3
    # Pega o último signal_id salvo no banco ou usa fixo
    simulate_tp1_and_tp2_hit("XAUUSD_BUY_TEST_1795806861")
