# send_message_fx.py
import json
from pathlib import Path
from datetime import datetime, timezone
import firebase_admin
from firebase_admin import credentials, messaging

BASE_DIR = Path(__file__).resolve().parent

# ========================= CONFIGURAÇÕES =========================
FIREBASE_KEYS = [
    BASE_DIR / "xauusd-elite-e6c4df10f0f4.json",
]
TOPIC = "signals"
# VVVV  EDITE A LINHA ABAIXO PARA MUDAR A MENSAGEM  VVVV
MESSAGE_TO_SEND = "The signals sent are in the GMT-3 time zone but work in real-time live."
# ^^^^  EDITE A LINHA ACIMA PARA MUDAR A MENSAGEM  ^^^^ 

firebase_apps = []

# ======================= INICIALIZAÇÃO =========================
def initialize_firebase():
    global firebase_apps
    for i, key_path in enumerate(FIREBASE_KEYS, start=1):
        app_name = f"msg_app_{i}"
        if key_path.exists():
            try:
                cred = credentials.Certificate(str(key_path))
                app_instance = firebase_admin.initialize_app(cred, name=app_name)
                firebase_apps.append((app_name, app_instance, key_path.name))
                print(f"Firebase [{key_path.name}] inicializado com sucesso.")
            except Exception as e:
                print(f"ERRO AO INICIALIZAR FIREBASE [{key_path.name}]: {e}")
        else:
            print(f"Arquivo de chave Firebase não encontrado: {key_path}")
    return len(firebase_apps) > 0

# ===================== FUNÇÃO DE ENVIO ======================
def send_custom_message(message_text, token=None):
    """Envia uma mensagem de texto simultaneamente para os apps Firebase"""

    message_payload = {
        'message': message_text,
        'timestamp': datetime.now(timezone.utc).isoformat() # Envia em UTC no formato ISO
    }

    data_payload = {
        'type': 'custom_message',
        'payload': json.dumps(message_payload, ensure_ascii=False)
    }

    # Prioridade alta no Android para acordar o app em Doze mode
    android_config = messaging.AndroidConfig(
        priority='high'
    )

    if token:
        message = messaging.Message(
            data=data_payload,
            android=android_config,
            token=token
        )
        target_desc = f"Token {token[:12]}..."
    else:
        message = messaging.Message(
            data=data_payload,
            android=android_config,
            topic=TOPIC
        )
        target_desc = f"Topic '{TOPIC}'"

    for app_name, app_instance, key_name in firebase_apps:
        try:
            response = messaging.send(message, app=app_instance)
            print(f"FCM [{key_name[:18]}] {target_desc} | ID: {response}")
        except Exception as e:
            print(f"ERRO AO ENVIAR MENSAGEM FCM [{key_name[:18]}]: {e}")

# ======================== EXECUÇÃO =========================
if __name__ == "__main__":
    if initialize_firebase():
        send_custom_message(MESSAGE_TO_SEND)
