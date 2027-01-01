import os
import json
import re
import asyncio
import emoji
from dotenv import load_dotenv
from pyrogram import Client
from pyrogram.raw import functions
from telegraph import Telegraph

load_dotenv()

# Tenta ler das Secrets ou .env
API_ID_RAW = os.getenv("API_ID", "0")
API_ID = int(API_ID_RAW) if API_ID_RAW.isdigit() else 0
API_HASH = os.getenv("API_HASH", "")
PYROGRAM_SESSION = os.getenv("PYROGRAM_SESSION") or os.getenv("SESSION_STRING", "")
TELEGRAPH_TOKEN = os.getenv("TELEGRAPH_TOKEN", "")
CHAT_ID_RAW = os.getenv("CHAT_ID", "0")
def _normalizar_chat_id(raw):
    # Supergroupo no Pyrogram precisa do prefixo -100. Se o Secret foi
    # salvo sem ele (positivo ou so com '-'), o get_chat da "Peer id invalid".
    digitos = raw.strip().lstrip("-")
    if not digitos.isdigit():
        return 0
    if digitos.startswith("100") and len(digitos) > 10:
        return -int(digitos)
    return -int("100" + digitos)

CHAT_ID = _normalizar_chat_id(CHAT_ID_RAW)

BOT_TARGET = "Quinellaadm_bot"
PATH_PAGINA = "Lista-de-animes-09-16-4"
JSON_FILE = "catalogo_memoria.json"

IGNORAR_TOPICOS = [
    "general", "geral", "bate-papo", "sugestões", "sugestoes", 
    "bate papo", "chat", "regras", "avisos"
]

def limpar_nome_para_slug(texto):
    texto_sem_emoji = emoji.replace_emoji(texto, replace='')
    slug = re.sub(r'[^a-zA-Z0-9_]', '_', texto_sem_emoji.strip().lower())
    slug = re.sub(r'_+', '_', slug).strip('_')
    return slug


async def main():
    print("🔎 Verificando credenciais carregadas...")
    print(f"-> API_ID: {API_ID}")
    print(f"-> API_HASH presente: {bool(API_HASH)}")
    print(f"-> PYROGRAM_SESSION presente: {bool(PYROGRAM_SESSION)}")
    print(f"-> TELEGRAPH_TOKEN presente: {bool(TELEGRAPH_TOKEN)}")
    print(f"-> CHAT_ID: {CHAT_ID}")

    if not API_ID or not API_HASH or not PYROGRAM_SESSION or not CHAT_ID:
        raise ValueError("❌ Uma ou mais Secrets/variáveis obrigatórias estão ausentes no GitHub Actions!")

    if os.path.exists(JSON_FILE):
        with open(JSON_FILE, "r", encoding="utf-8") as f:
            memoria = json.load(f)
    else:
        memoria = {}

    novos_animes = []

    app = Client("ygg_userbot", api_id=API_ID, api_hash=API_HASH, session_string=PYROGRAM_SESSION, in_memory=True)

    async with app:
        try:
            chat_obj = await app.get_chat(CHAT_ID)
        except Exception:
            # Sessao nova ainda nao conhece o grupo: procura nos dialogos.
            chat_obj = None
            async for dialog in app.get_dialogs():
                if str(abs(dialog.chat.id)).endswith(str(abs(CHAT_ID))[3:]):
                    chat_obj = dialog.chat
                    break
            if chat_obj is None:
                raise
        print(f"Grupo encontrado: {chat_obj.title}")
        peer = await app.resolve_peer(chat_obj.id)
        
        # Paginacao manual da API crua, deduplicando por id e parando
        # so quando alcancar o total oficial ou nao vier nada novo.
        todos_topicos = []
        vistos_ids = set()
        offset_date = offset_id = offset_topic_id = 0
        total_oficial = None
        while True:
            res = await app.invoke(
                functions.channels.GetForumTopics(
                    channel=peer, q="",
                    offset_date=offset_date, offset_id=offset_id,
                    offset_topic=offset_topic_id, limit=100,
                )
            )
            if total_oficial is None:
                total_oficial = getattr(res, "count", None)
                print(f"Total oficial de topicos (Telegram): {total_oficial}")
            novos = [t for t in res.topics if t.id not in vistos_ids]
            for t in novos:
                vistos_ids.add(t.id)
                todos_topicos.append(t)
            print(f"Pagina: {len(res.topics)} topicos, {len(novos)} novos, acumulado {len(todos_topicos)}")
            if not res.topics or not novos:
                break
            if total_oficial and len(todos_topicos) >= total_oficial:
                break
            ultimo = res.topics[-1]
            offset_topic_id = ultimo.id
            offset_id = getattr(ultimo, "top_message", 0) or 0
            data = getattr(ultimo, "date", 0) or 0
            for msg in getattr(res, "messages", []) or []:
                if getattr(msg, "id", None) == offset_id:
                    data = getattr(msg, "date", data) or data
                    break
            offset_date = int(data.timestamp()) if hasattr(data, "timestamp") else int(data)
            print(f"Offset: topic={offset_topic_id} id={offset_id} date={offset_date}")
        print(f"Topicos lidos do grupo: {len(todos_topicos)}")

        todos_topicos.sort(key=lambda x: getattr(x, 'id', 0))
        print(f"Topicos no grupo: {len(todos_topicos)} | Catalogo antes: {len(memoria)}")

        # Catalogo reconstruido dos topicos atuais: quantidade e nome
        # de todos, sem editar nome nenhum. Aviso so para id novo.
        memoria_antiga = {k: v for k, v in memoria.items() if not k.startswith("_")}
        paginas_antigas = memoria.get("_paginas", [])
        memoria = {}
        ignorados = 0
        for topic in todos_topicos:
            nome_topico = getattr(topic, 'title', '').strip()
            topic_id = getattr(topic, 'id', None)
            if not nome_topico or not topic_id:
                continue
            nome_limpo = emoji.replace_emoji(nome_topico, replace='').strip().lower()
            if any(termo in nome_limpo for termo in IGNORAR_TOPICOS):
                ignorados += 1
                continue
            slug = limpar_nome_para_slug(nome_topico)
            item = {
                "id": topic_id,
                "nome": nome_topico,
                "link_bot": f"https://t.me/{BOT_TARGET}?start={slug}",
                "link_direto": memoria_antiga.get(str(topic_id), {}).get("link_direto", "")
            }
            memoria[str(topic_id)] = item
            if str(topic_id) not in memoria_antiga:
                novos_animes.append(item)
        print(f"Topicos ignorados (geral/chat/regras): {ignorados} | Catalogo: {len(memoria)} titulos")

        if novos_animes or len(memoria) != len(memoria_antiga):
            print(f"✨ {len(novos_animes)} novo(s) anime(s) encontrado(s)!")

            with open(JSON_FILE, "w", encoding="utf-8") as f:
                json.dump(memoria, f, ensure_ascii=False, indent=2)

            itens = sorted(memoria.values(), key=lambda x: x["nome"].lower())
            def montar(parte, total_partes, links_partes=""):
                h = (f"<h3>Yggdrasil Animes VIP - Catálogo Oficial</h3>"
                     f"<p>📊 Total de animes disponíveis: {len(itens)}</p>"
                     f"<p>Clique no título para acessar via bot:</p>{links_partes}<hr><ul>")
                for a in parte:
                    h += f'<li><a href="{a["link_bot"]}">{a["nome"]}</a></li>'
                return h + "</ul>"
            # Divide em partes que cabem no limite do Telegraph.
            partes, atual, tamanho = [], [], 0
            for a in itens:
                linha = len(a["nome"]) + len(a["link_bot"]) + 30
                if atual and tamanho + linha > 28000:
                    partes.append(atual); atual, tamanho = [], 0
                atual.append(a); tamanho += linha
            if atual:
                partes.append(atual)
            t = Telegraph(access_token=TELEGRAPH_TOKEN)
            caminhos = [PATH_PAGINA]
            for i, parte in enumerate(partes[1:], 2):
                html_parte = montar(parte, len(partes))
                if i - 2 < len(paginas_antigas):
                    caminho = paginas_antigas[i - 2]
                    t.edit_page(path=caminho, title=f"Lista de Animes - Parte {i}",
                                html_content=html_parte, author_name="Yggdrasil VIP")
                else:
                    criada = t.create_page(title=f"Lista de Animes - Parte {i}",
                                           html_content=html_parte, author_name="Yggdrasil VIP")
                    caminho = criada["path"]
                caminhos.append(caminho)
            links = ""
            if len(partes) > 1:
                links = "<p>" + " | ".join(
                    f'<a href="https://telegra.ph/{c}">Parte {i}</a>'
                    for i, c in enumerate(caminhos, 1)) + "</p>"
                # Reescreve as partes extras ja com os links de navegacao.
                for i, parte in enumerate(partes[1:], 2):
                    t.edit_page(path=caminhos[i - 1], title=f"Lista de Animes - Parte {i}",
                                html_content=montar(parte, len(partes), links),
                                author_name="Yggdrasil VIP")
            t.edit_page(path=PATH_PAGINA, title="Lista de Animes",
                        html_content=montar(partes[0], len(partes), links),
                        author_name="Yggdrasil VIP")
            memoria["_paginas"] = caminhos[1:]
            with open(JSON_FILE, "w", encoding="utf-8") as f:
                json.dump(memoria, f, ensure_ascii=False, indent=2)
            print(f"Telegraph: {len(partes)} parte(s): {caminhos}")
            print("🎉 Telegraph atualizado!")

            if len(novos_animes) > 20:
                print(f"Reconstrucao do catalogo: {len(novos_animes)} titulos, sem aviso em massa.")
                novos_animes = []
            if len(novos_animes) > 5:
                # Muitos de uma vez (ex.: retorno apos pausa): um aviso so,
                # para nao inundar o grupo com dezenas de mensagens.
                nomes = "\n".join(f"📌 {a['nome']}" for a in novos_animes[:30])
                extra = f"\n... e mais {len(novos_animes) - 30}" if len(novos_animes) > 30 else ""
                await app.send_message(CHAT_ID, (
                    f"🆕 **{len(novos_animes)} NOVOS ANIMES NO CATÁLOGO!**\n\n"
                    f"{nomes}{extra}\n\n"
                    f"📖 **Catálogo Completo:** https://telegra.ph/{PATH_PAGINA}"
                ))
                print(f"Aviso unico enviado ({len(novos_animes)} animes).")
                novos_animes = []
            for a in novos_animes:
                msg = (
                    f"🆕 **NOVO ANIME ADICIONADO AO CATÁLOGO!**\n\n"
                    f"📌 **Nome:** {a['nome']}\n"
                    f"🤖 **Acesse via Bot:** {a['link_bot']}\n\n"
                    f"📖 **Catálogo Completo:** https://telegra.ph/{PATH_PAGINA}"
                )
                await app.send_message(CHAT_ID, msg)
                print(f"📢 Aviso enviado no grupo: {a['nome']}")
        else:
            print("✅ Nenhum novo anime. Tudo atualizado!")

if __name__ == "__main__":
    asyncio.run(main())
