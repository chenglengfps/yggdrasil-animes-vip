"""Lista seus grupos/canais do Telegram com o ID de cada um.

Rode no Termux:
    python listar_grupos.py

Pede API_ID, API_HASH, telefone e codigo (igual ao gerar_sessao).
No fim, mostra nome e ID dos grupos e canais. O ID do grupo VIP
vai no Secret CHAT_ID do repositorio yggdrasil-animes-vip.
"""

import asyncio
import getpass
import os

from pyrogram import Client
from pyrogram.enums import ChatType


async def main():
    api_id = os.environ.get("API_ID") or input("API_ID: ").strip()
    api_hash = os.environ.get("API_HASH") or getpass.getpass("API_HASH: ").strip()
    if not api_id.isdigit() or not api_hash:
        print("API_ID/API_HASH invalidos.")
        return
    async with Client("listar", api_id=int(api_id), api_hash=api_hash, in_memory=True) as app:
        print("\nGrupos e canais da sua conta:\n")
        async for dialog in app.get_dialogs():
            chat = dialog.chat
            if chat.type in (ChatType.SUPERGROUP, ChatType.GROUP, ChatType.CHANNEL):
                print(f"{chat.title}  ->  {chat.id}")


if __name__ == "__main__":
    asyncio.run(main())
