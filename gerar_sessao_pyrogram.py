"""Gera uma sessao Pyrogram nova para o catalogo VIP.

Rode no Termux (celular), nunca em site de terceiros:
    pip install pyrogram tgcrypto
    python gerar_sessao_pyrogram.py

Ele pede API_ID e API_HASH (de my.telegram.org), seu numero de telefone
e o codigo que o Telegram manda. No fim, imprime a session string.

A session string e a chave da sua conta: copie direto para o Secret
SESSION_STRING do repositorio yggdrasil-animes-vip no GitHub.
Nunca mande a session string em chat nenhum.
"""

import asyncio
import getpass
import os

from pyrogram import Client


async def main():
    api_id = os.environ.get("API_ID") or input("API_ID: ").strip()
    api_hash = os.environ.get("API_HASH") or getpass.getpass("API_HASH: ").strip()
    if not api_id.isdigit() or not api_hash:
        print("API_ID/API_HASH invalidos. Pegue em my.telegram.org > API development tools.")
        return
    async with Client(
        "sessao_vip",
        api_id=int(api_id),
        api_hash=api_hash,
        in_memory=True,
    ) as app:
        me = await app.get_me()
        print(f"\nLogado como: {me.first_name} (@{me.username})")
        print("\n" + "=" * 50)
        print("Sua nova SESSION_STRING (copie para o Secret do GitHub):\n")
        print(await app.export_session_string())
        print("=" * 50)
        print("Nao mande isso em chat nenhum.")


if __name__ == "__main__":
    asyncio.run(main())
