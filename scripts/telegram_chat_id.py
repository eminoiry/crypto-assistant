"""Mostra o chat id para vincular o bot. Passos: 1) crie o bot com @BotFather e ponha o token no .env
(TELEGRAM_BOT_TOKEN=...); 2) abra o bot no Telegram e mande /start; 3) rode este script e copie o número
para TELEGRAM_CHAT_ID no .env. O token nunca é impresso."""
import logging, os, sys
import httpx

logging.getLogger("httpx").setLevel(logging.WARNING)   # o log do httpx traz a URL com o token
from dotenv import load_dotenv

load_dotenv()
token = os.getenv("TELEGRAM_BOT_TOKEN", "")
if not token:
    sys.exit("Falta TELEGRAM_BOT_TOKEN no .env")
try:
    r = httpx.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=15)
    r.raise_for_status()
except Exception as e:                      # a mensagem de erro do httpx traz a URL (com o token): mostra só o tipo
    sys.exit(f"Não consegui falar com o Telegram ({type(e).__name__}).")
chats = {(u["message"]["chat"]["id"], u["message"]["chat"].get("first_name", "")) for u in r.json()["result"] if "message" in u}
print("Chats que falaram com o bot:", *sorted(chats), sep="\n  ") if chats else print("Nenhuma mensagem ainda: mande /start ao bot e rode de novo.")
