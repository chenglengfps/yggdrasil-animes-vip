"""Verifica os nomes dos animes do catalogo na AniList.

Rode no Termux ou no GitHub Actions:
    python verificar_nomes.py

Le catalogo_memoria.json, consulta cada titulo na AniList e gera
relatorio_nomes.md com tres grupos:
- OK: nome bate com romaji/ingles/original ou sinonimo conhecido.
- SUGESTAO: achou um anime parecido, mas o nome nao bate exatamente.
  Mostra nome em romaji, ingles e japones para voce conferir.
- NAO ENCONTRADO: a AniList nao achou (pode ser nome em portugues,
  desenho nao japones, ou erro de digitacao).

Nada e renomeado automaticamente. A renomeacao dos topicos so acontece
depois, com a lista aprovada por voce.
"""

import json
import os
import re
import time
import unicodedata
import difflib
import urllib.error
import urllib.request

CATALOGO = "catalogo_memoria.json"
RELATORIO = "relatorio_nomes.md"
CACHE = "verificacao_cache.json"
QUERY = """
query ($s: String) {
  Media(search: $s, type: ANIME) {
    title { romaji english native }
    synonyms
  }
}
"""


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texto.lower()).strip()


def variantes(nome):
    """Formas de buscar: nome inteiro, antes do parenteses, partes do '/'."""
    limpo = re.sub(r"\b(dublado|legendado|dub|leg)\b", "", nome, flags=re.I)
    limpo = re.sub(r"\(\s*(dub|leg|dublado|legendado)\s*\)", "", limpo, flags=re.I)
    limpo = re.sub(r"\b(19|20)\d{2}\b", "", limpo).strip(" -")
    partes = [limpo]
    sem_parenteses = re.sub(r"\([^)]*\)", "", limpo).strip()
    if sem_parenteses and sem_parenteses != limpo:
        partes.append(sem_parenteses)
    for parte in re.split(r"\s*/\s*", limpo):
        parte = re.sub(r"\([^)]*\)", "", parte).strip()
        if parte and parte not in partes:
            partes.append(parte)
    if ":" in limpo:
        partes.append(limpo.split(":")[0].strip())
    dentro = re.findall(r"\(([^)]*)\)", limpo)
    partes.extend(d.strip() for d in dentro if d.strip())
    return partes


def buscar_anilist(termo):
    req = urllib.request.Request(
        "https://graphql.anilist.co",
        data=json.dumps({"query": QUERY, "variables": {"s": termo}}).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "yggdrasil-catalogo/1.0"},
    )
    for tentativa in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                dados = json.loads(resp.read())
            return (dados.get("data") or {}).get("Media")
        except urllib.error.HTTPError as e:
            if e.code == 429 and tentativa < 2:
                time.sleep(5 * (tentativa + 1))
                continue
            raise


def verificar(nome):
    erros = 0
    for termo in variantes(nome):
        try:
            media = buscar_anilist(termo)
        except Exception:
            erros += 1
            time.sleep(2)
            continue
        time.sleep(0.7)  # respeita o limite da AniList
        if not media:
            continue
        titulos = media.get("title") or {}
        conhecidos = [titulos.get("romaji"), titulos.get("english"),
                      titulos.get("native")] + (media.get("synonyms") or [])
        alvo = {normalizar(v) for v in variantes(nome)}
        conhecidos_norm = {normalizar(c) for c in conhecidos if c}
        if alvo & conhecidos_norm:
            return {"status": "ok", "titulos": titulos}
        semelhanca = max(
            (difflib.SequenceMatcher(None, a, c).ratio() for a in alvo for c in conhecidos_norm),
            default=0,
        )
        if semelhanca >= 0.55:
            return {"status": "sugestao", "titulos": titulos}
    if erros:
        return {"status": "erro", "titulos": {}}
    return {"status": "nao_encontrado", "titulos": {}}


def main():
    with open(CATALOGO, encoding="utf-8") as f:
        catalogo = json.load(f)
    cache = {}
    if os.path.exists(CACHE):
        with open(CACHE, encoding="utf-8") as f:
            cache = json.load(f)

    resultados = {}
    nomes = sorted({item["nome"] for item in catalogo.values()}, key=str.lower)
    for i, nome in enumerate(nomes, 1):
        if nome not in cache:
            print(f"[{i}/{len(nomes)}] {nome}")
            cache[nome] = verificar(nome)
            with open(CACHE, "w", encoding="utf-8") as f:
                json.dump(cache, f, ensure_ascii=False, indent=2)
        resultados[nome] = cache[nome]

    ok = [n for n, r in resultados.items() if r["status"] == "ok"]
    sugestoes = [(n, r["titulos"]) for n, r in resultados.items() if r["status"] == "sugestao"]
    nao = [n for n, r in resultados.items() if r["status"] == "nao_encontrado"]

    linhas = [
        "# Relatorio de nomes do catalogo VIP",
        "",
        f"Total: {len(nomes)} | OK: {len(ok)} | Sugestoes: {len(sugestoes)} | Nao encontrados: {len(nao)}",
        "",
        "## Sugestoes para conferir",
        "",
        "| Nome atual | Romaji | Ingles | Japones |",
        "|---|---|---|---|",
    ]
    for nome, t in sugestoes:
        linhas.append(f"| {nome} | {t.get('romaji') or ''} | {t.get('english') or ''} | {t.get('native') or ''} |")
    linhas += ["", "## Nao encontrados na AniList", ""]
    linhas += [f"- {n}" for n in nao]
    linhas += ["", "## OK", ""]
    linhas += [f"- {n}" for n in ok]

    with open(RELATORIO, "w", encoding="utf-8") as f:
        f.write("\n".join(linhas) + "\n")
    print(f"\nPronto: {len(ok)} OK, {len(sugestoes)} sugestoes, {len(nao)} nao encontrados.")
    print(f"Relatorio em {RELATORIO}")


if __name__ == "__main__":
    main()
