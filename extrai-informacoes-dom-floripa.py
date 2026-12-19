    
import csv
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

try:
    from zoneinfo import ZoneInfo

    FUSO_HORARIO = ZoneInfo("America/Sao_Paulo")
except Exception:
    FUSO_HORARIO = None


# ============================================================
# CONFIGURAÇÃO
# ============================================================
AGORA = datetime.now(FUSO_HORARIO) if FUSO_HORARIO else datetime.now()
DATA_INICIAL = os.environ.get("DATA_INICIAL", "10/12/2026")
DATA_FINAL = AGORA.strftime("%d/%m/%Y")
URL = "https://diariomunicipal.sc.gov.br/"

PARAMS = {
    "r": "site/portal",
    "q": '"cargo de engenheiro civil"',
    "codigoEntidade": "92",
    "dataInicial": DATA_INICIAL,
    "dataFinal": DATA_FINAL,
}

DIRETORIO_BASE = Path(__file__).resolve().parent
ARQUIVO_SAIDA_CSV = DIRETORIO_BASE / "nomeacoes_engenheiro_civil.csv"
ARQUIVO_SAIDA_JSON = DIRETORIO_BASE / "dados.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
    )
}


# ============================================================
# EXTRAÇÃO DOS DADOS
# ============================================================

def extrair_nome_portaria(titulo):
    titulo = re.sub(r"\s+", " ", titulo).strip()

    padrao = (
        r"PORTARIA\s+DE\s+NOMEAÇÃO\s+"
        r"N[º°.]?\s*([\d.]+-\d{4})\s*[-–—]\s*"
        r"(.+?)\s*[-–—]\s*ENGENHEIRO\s+CIVIL"
    )

    resultado = re.search(padrao, titulo, re.IGNORECASE)

    if resultado:
        return {
            "numero_portaria": resultado.group(1).strip(),
            "nome": resultado.group(2).strip(),
        }

    return None


def extrair_link_elemento(elemento, url_base):
    if elemento.name == "a" and elemento.get("href"):
        return urljoin(url_base, elemento["href"])

    link_interno = elemento.find("a", href=True)
    if link_interno:
        return urljoin(url_base, link_interno["href"])

    link_pai = elemento.find_parent("a", href=True)
    if link_pai:
        return urljoin(url_base, link_pai["href"])

    return ""


def chave_ordenacao_portaria(item):
    numero_portaria = item.get("numero_portaria", "")
    match = re.match(r"^([\d.]+)-(\d{4})$", numero_portaria)
    if match:
        numero = int(match.group(1).replace(".", ""))
        ano = int(match.group(2))
        return (0, ano, numero, numero_portaria)
    return (1, 0, 0, numero_portaria)


# ============================================================
# IDENTIFICAÇÃO DA PRÓXIMA PÁGINA
# ============================================================

def encontrar_proxima_pagina(soup, url_atual):
    links = soup.find_all("a", href=True)

    # Primeiro tenta encontrar o link explícito de próxima página.
    for link in links:
        texto = link.get_text(" ", strip=True).lower()
        rel = link.get("rel", [])

        if isinstance(rel, str):
            rel = [rel]

        if "next" in rel or texto in ["próxima", "proxima", "next", "»", "›"]:
            return urljoin(url_atual, link["href"])

    # Alternativamente, procura páginas numeradas.
    pagina_atual = int(
        parse_qs(urlparse(url_atual).query).get("page", ["1"])[0]
    )

    paginas = []

    for link in links:
        href = link["href"]

        if "page=" not in href:
            continue

        url_link = urljoin(url_atual, href)

        pagina = parse_qs(urlparse(url_link).query).get("page", [None])[0]

        if pagina and pagina.isdigit() and int(pagina) > pagina_atual:
            paginas.append((int(pagina), url_link))

    if paginas:
        return min(paginas, key=lambda x: x[0])[1]

    return None


# ============================================================
# BUSCA E PROCESSAMENTO
# ============================================================

def extrair_de_html(html, url_base, registros_por_portaria):
    soup = BeautifulSoup(html, "html.parser")
    encontrados_na_pagina = []

    # Procura títulos de publicações nos cabeçalhos e links.
    elementos = soup.find_all(["h1", "h2", "h3", "h4", "h5", "a"])

    for elemento in elementos:
        titulo = elemento.get_text(" ", strip=True)

        if not titulo:
            continue

        titulo_upper = titulo.upper()
        if "PORTARIA DE NOMEAÇÃO" not in titulo_upper:
            continue

        if "ENGENHEIRO CIVIL" not in titulo_upper:
            continue

        dados = extrair_nome_portaria(titulo)

        if dados is None:
            continue

        link = extrair_link_elemento(elemento, url_base)
        chave = dados["numero_portaria"]

        if chave in registros_por_portaria:
            if not registros_por_portaria[chave]["link"] and link:
                registros_por_portaria[chave]["link"] = link
            continue

        dados["link"] = link
        registros_por_portaria[chave] = dados
        encontrados_na_pagina.append(dados)

    return soup, encontrados_na_pagina


def buscar_nomeacoes():
    session = requests.Session()
    session.headers.update(HEADERS)

    url_atual = URL
    params = PARAMS.copy()

    registros_por_portaria = {}
    paginas_visitadas = set()
    houve_erro = False
    numero_pagina = 0

    while url_atual:
        if url_atual in paginas_visitadas:
            break

        paginas_visitadas.add(url_atual)
        numero_pagina += 1

        print(f"Consultando página {numero_pagina}...")

        try:
            response = session.get(
                url_atual,
                params=params if numero_pagina == 1 else None,
                timeout=30,
            )
            response.raise_for_status()

        except requests.RequestException as erro:
            print(f"Erro na consulta: {erro}")
            houve_erro = True
            break

        params = None

        soup, encontrados = extrair_de_html(
            response.text,
            response.url,
            registros_por_portaria,
        )

        for dados in encontrados:
            print(
                f"  Encontrado: {dados['numero_portaria']} | "
                f"{dados['nome']}"
            )

        url_atual = encontrar_proxima_pagina(soup, response.url)

        time.sleep(0.5)

    resultados = sorted(
        registros_por_portaria.values(),
        key=chave_ordenacao_portaria,
    )

    return resultados, houve_erro


# ============================================================
# PERSISTÊNCIA E EXIBIÇÃO
# ============================================================

def salvar_csv(resultados, caminho):
    with open(caminho, "w", encoding="utf-8-sig", newline="") as arquivo:
        writer = csv.DictWriter(
            arquivo,
            fieldnames=["numero_portaria", "nome", "link"],
            delimiter=";",
        )
        writer.writeheader()
        for item in resultados:
            writer.writerow(item)


def salvar_json(resultados, caminho):
    url_busca = f"{URL}?{urlencode(PARAMS)}"
    payload = {
        "titulo": "Nomeações — Engenheiro Civil (Prefeitura de Florianópolis)",
        "entidade": "Prefeitura Municipal de Florianópolis",
        "codigo_entidade": PARAMS["codigoEntidade"],
        "cargo": "Engenheiro Civil",
        "consulta": PARAMS["q"],
        "periodo_inicial": DATA_INICIAL,
        "periodo_final": DATA_FINAL,
        "atualizado_em": AGORA.isoformat(timespec="seconds"),
        "url_busca": url_busca,
        "total": len(resultados),
        "nomeacoes": resultados,
    }

    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(payload, arquivo, ensure_ascii=False, indent=2)
        arquivo.write("\n")


def imprimir_tabela(resultados):
    print("\n" + "=" * 60)
    print(f"Total de nomeações encontradas: {len(resultados)}")
    print("=" * 60)

    if not resultados:
        print("Nenhuma nomeação encontrada no período consultado.")
        return

    largura_portaria = max(
        len("numero_portaria"),
        max(len(r["numero_portaria"]) for r in resultados),
    )
    print(f"{'numero_portaria':<{largura_portaria}}  nome")
    print(f"{'-' * largura_portaria}  {'-' * 30}")
    for r in resultados:
        print(f"{r['numero_portaria']:<{largura_portaria}}  {r['nome']}")


# ============================================================
# EXECUÇÃO
# ============================================================

def main():
    resultados, houve_erro = buscar_nomeacoes()

    if houve_erro:
        print(
            "\nAtenção: a consulta falhou antes de concluir. "
            "Os arquivos existentes foram preservados."
        )
        sys.exit(1)

    salvar_csv(resultados, ARQUIVO_SAIDA_CSV)
    salvar_json(resultados, ARQUIVO_SAIDA_JSON)
    imprimir_tabela(resultados)

    print(f"\nArquivos salvos:")
    print(f"  - {ARQUIVO_SAIDA_CSV.name}")
    print(f"  - {ARQUIVO_SAIDA_JSON.name}")


if __name__ == "__main__":
    main()
