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

async def verificar_lote_nomes(app, memoria, lote=30):
    """Verifica um lote de nomes na AniList e avisa o dono nas Mensagens Salvas.

    Nada e renomeado: sugestoes vao para o dono conferir e aprovar.
    O resultado fica em item["verificacao"] na memoria do catalogo.
    """
    from verificar_nomes import verificar
    pendentes = [i for i in sorted(memoria.values(), key=lambda x: x["nome"].lower())
                 if "verificacao" not in i][:lote]
    if not pendentes:
        print("Nomes: todos ja verificados.")
        return
    sugestoes, nao = [], []
    for item in pendentes:
        resultado = await asyncio.to_thread(verificar, item["nome"])
        item["verificacao"] = resultado
        if resultado["status"] == "sugestao":
            sugestoes.append((item["nome"], resultado["titulos"]))
        elif resultado["status"] == "nao_encontrado":
            nao.append(item["nome"])
    with open(JSON_FILE, "w", encoding="utf-8") as f:
        json.dump(memoria, f, ensure_ascii=False, indent=2)
    restantes = sum(1 for i in memoria.values() if "verificacao" not in i)
    print(f"Nomes verificados neste lote: {len(pendentes)} | sugestoes: {len(sugestoes)} | "
          f"nao encontrados: {len(nao)} | restantes: {restantes}")
    if sugestoes or nao:
        linhas = [f"🔎 **Verificação de nomes do catálogo VIP** ({len(pendentes)} neste lote, {restantes} restantes)\n"]
        for nome, t in sugestoes:
            linhas.append(f"• **{nome}**\n  Romaji: {t.get('romaji') or '-'}\n"
                          f"  Inglês: {t.get('english') or '-'}\n  Japonês: {t.get('native') or '-'}")
        for nome in nao:
            linhas.append(f"• **{nome}** — não encontrado na AniList")
        linhas.append("\nNada foi renomeado. Confira e me diga o padrão que quer.")
        await app.send_message("me", "\n".join(linhas)[:4000])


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
            offset_date = int(data.timestamp()) if hasattr(data, "timestamp") else int(data)
        print(f"Topicos lidos do grupo: {len(todos_topicos)}")

        todos_topicos.sort(key=lambda x: getattr(x, 'id', 0))
        print(f"Topicos no grupo: {len(todos_topicos)} | Catalogo antes: {len(memoria)}")

        vistos_slugs = {limpar_nome_para_slug(v["nome"]) for v in memoria.values()}

        for topic in todos_topicos:
            nome_topico = getattr(topic, 'title', '').strip()
            topic_id = getattr(topic, 'id', None)

            if not nome_topico or not topic_id:
                continue

            nome_limpo = emoji.replace_emoji(nome_topico, replace='').strip().lower()
            if any(termo in nome_limpo for termo in IGNORAR_TOPICOS):
                continue

            slug = limpar_nome_para_slug(nome_topico)
            str_id = str(topic_id)

            if slug not in vistos_slugs and str_id not in memoria:
                item = {
                    "id": topic_id,
                    "nome": nome_topico,
                    "link_bot": f"https://t.me/{BOT_TARGET}?start={slug}",
                    "link_direto": ""
                }
                memoria[str_id] = item
                vistos_slugs.add(slug)
                novos_animes.append(item)

        if novos_animes:
            print(f"✨ {len(novos_animes)} novo(s) anime(s) encontrado(s)!")

            with open(JSON_FILE, "w", encoding="utf-8") as f:
                json.dump(memoria, f, ensure_ascii=False, indent=2)

            html = f"<h3>Yggdrasil Animes VIP - Catálogo Oficial</h3><p>📊 Total de animes disponíveis: {len(memoria)}</p><p>Clique no título para acessar via bot:</p><hr><ul>"
            for a in sorted(memoria.values(), key=lambda x: x["nome"].lower()):
                html += f'<li><a href="{a["link_bot"]}">{a["nome"]}</a></li>'
            html += "</ul>"

            t = Telegraph(access_token=TELEGRAPH_TOKEN)
            t.edit_page(path=PATH_PAGINA, title="Lista de Animes", html_content=html, author_name="Yggdrasil VIP")
            print("🎉 Telegraph atualizado!")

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
        await verificar_lote_nomes(app, memoria)

if __name__ == "__main__":
    asyncio.run(main())
