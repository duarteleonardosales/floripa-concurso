    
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

PARAMETROS_PAGINA = ("AtoASolrDocument_page", "page")


def extrair_numero_pagina(url):
    query = parse_qs(urlparse(url).query)
    for chave in PARAMETROS_PAGINA:
        valores = query.get(chave)
        if valores and valores[0].isdigit():
            return int(valores[0])
    return None


def link_desabilitado(link):
    classes = set(link.get("class") or [])
    if link.get("aria-disabled") == "true":
        return True
    if classes & {"disabled", "hidden"}:
        return True

    pai = link.find_parent("li")
    if pai:
        classes_pai = set(pai.get("class") or [])
        if classes_pai & {"disabled", "hidden"}:
            return True

    return False


def encontrar_proxima_pagina(soup, url_atual, pagina_atual=None):
    if pagina_atual is None:
        pagina_atual = extrair_numero_pagina(url_atual) or 1

    links = soup.find_all("a", href=True)

    # Primeiro tenta encontrar o link explícito de próxima página.
    for link in links:
        if link_desabilitado(link):
            continue

        texto = re.sub(r"\s+", " ", link.get_text(" ", strip=True)).lower()
        rel = link.get("rel", [])
        if isinstance(rel, str):
            rel = [rel]

        pai = link.find_parent("li")
        classes_pai = set(pai.get("class") or []) if pai else set()

        eh_proxima = (
            "next" in rel
            or "next" in classes_pai
            or texto in ["próxima", "proxima", "próximo", "proximo", "next", "»", "›", ">"]
            or re.match(r"^pr[oó]xim[ao]\b", texto) is not None
        )

        if not eh_proxima:
            continue

        url_link = urljoin(url_atual, link["href"])
        pagina_destino = extrair_numero_pagina(url_link)
        if pagina_destino is None or pagina_destino > pagina_atual:
            return url_link

    # Alternativamente, procura páginas numeradas (ex.: AtoASolrDocument_page=2).
    paginas = []

    for link in links:
        if link_desabilitado(link):
            continue

        url_link = urljoin(url_atual, link["href"])
        pagina = extrair_numero_pagina(url_link)

        if pagina is not None and pagina > pagina_atual:
            paginas.append((pagina, url_link))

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


def requisitar_pagina(session, url, params, numero_pagina):
    max_tentativas = 3
    ultimo_erro = None

    for tentativa in range(1, max_tentativas + 1):
        try:
            response = session.get(
                url,
                params=params,
                timeout=60,
            )
            response.raise_for_status()
            return response, None

        except requests.RequestException as erro:
            ultimo_erro = erro
            print(
                f"  Tentativa {tentativa}/{max_tentativas} falhou "
                f"na página {numero_pagina}: {erro}"
            )
            if tentativa < max_tentativas:
                time.sleep(3 * tentativa)

    return None, ultimo_erro


def buscar_nomeacoes():
    session = requests.Session()
    session.headers.update(HEADERS)

    url_atual = URL
    params = PARAMS.copy()

    registros_por_portaria = {}
    paginas_visitadas = set()
    numeros_pagina_visitados = set()
    houve_erro = False
    numero_pagina = 0

    while url_atual:
        if url_atual in paginas_visitadas:
            break

        paginas_visitadas.add(url_atual)
        numero_pagina += 1

        print(f"Consultando página {numero_pagina}...")

        max_tentativas_vazia = 3 if numero_pagina == 1 else 1
        response = None
        soup = None
        encontrados = []

        for tentativa in range(1, max_tentativas_vazia + 1):
            response, erro = requisitar_pagina(
                session,
                url_atual,
                params if numero_pagina == 1 else None,
                numero_pagina,
            )

            if erro is not None:
                print(f"Erro na consulta: {erro}")
                houve_erro = True
                break

            soup, encontrados = extrair_de_html(
                response.text,
                response.url,
                registros_por_portaria,
            )

            if encontrados or numero_pagina > 1:
                break

            html_upper = response.text.upper()
            print(
                f"  Aviso: tentativa {tentativa}/{max_tentativas_vazia} na página 1 "
                f"retornou 0 nomeações (status={response.status_code}, "
                f"bytes={len(response.text)}, "
                f"tem_portaria={'PORTARIA' in html_upper}, "
                f"tem_engenheiro={'ENGENHEIRO' in html_upper})."
            )
            if tentativa < max_tentativas_vazia:
                time.sleep(3 * tentativa)

        if houve_erro or response is None:
            break

        params = None

        pagina_atual = extrair_numero_pagina(response.url) or 1
        if pagina_atual in numeros_pagina_visitados:
            break
        numeros_pagina_visitados.add(pagina_atual)
        paginas_visitadas.add(response.url)

        for dados in encontrados:
            print(
                f"  Encontrado: {dados['numero_portaria']} | "
                f"{dados['nome']}"
            )

        url_atual = encontrar_proxima_pagina(soup, response.url, pagina_atual)

        time.sleep(0.5)

    resultados = sorted(
        registros_por_portaria.values(),
        key=chave_ordenacao_portaria,
    )

    return resultados, houve_erro


# ============================================================
# PERSISTÊNCIA, MESCLAGEM E EXIBIÇÃO
# ============================================================

def carregar_registros_existentes(caminho_json, caminho_csv):
    registros = {}

    if caminho_json.exists():
        try:
            with open(caminho_json, "r", encoding="utf-8") as arquivo:
                dados = json.load(arquivo)
            for item in dados.get("nomeacoes", []):
                numero = str(item.get("numero_portaria", "")).strip()
                nome = str(item.get("nome", "")).strip()
                link = str(item.get("link", "")).strip()
                if numero and nome:
                    registros[numero] = {
                        "numero_portaria": numero,
                        "nome": nome,
                        "link": link,
                    }
        except (OSError, json.JSONDecodeError, AttributeError) as erro:
            print(f"Aviso: não foi possível ler {caminho_json.name}: {erro}")

    if not registros and caminho_csv.exists():
        try:
            with open(caminho_csv, "r", encoding="utf-8-sig", newline="") as arquivo:
                reader = csv.DictReader(arquivo, delimiter=";")
                for row in reader:
                    numero = str(row.get("numero_portaria", "")).strip()
                    nome = str(row.get("nome", "")).strip()
                    link = str(row.get("link", "")).strip()
                    if numero and nome:
                        registros[numero] = {
                            "numero_portaria": numero,
                            "nome": nome,
                            "link": link,
                        }
        except OSError as erro:
            print(f"Aviso: não foi possível ler {caminho_csv.name}: {erro}")

    return list(registros.values())


def mesclar_registros(existentes, novos):
    mesclados = {}

    for item in existentes:
        chave = item["numero_portaria"]
        mesclados[chave] = {
            "numero_portaria": chave,
            "nome": item["nome"],
            "link": item.get("link", ""),
        }

    adicionados = 0
    for item in novos:
        chave = item["numero_portaria"]
        if chave not in mesclados:
            adicionados += 1
            mesclados[chave] = {
                "numero_portaria": chave,
                "nome": item["nome"],
                "link": item.get("link", ""),
            }
        else:
            if not mesclados[chave]["link"] and item.get("link"):
                mesclados[chave]["link"] = item["link"]
            if item.get("nome"):
                mesclados[chave]["nome"] = item["nome"]

    resultados = sorted(mesclados.values(), key=chave_ordenacao_portaria)
    return resultados, adicionados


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
    existentes = carregar_registros_existentes(
        ARQUIVO_SAIDA_JSON,
        ARQUIVO_SAIDA_CSV,
    )

    novos_resultados, houve_erro = buscar_nomeacoes()

    if houve_erro:
        print(
            "\nAtenção: a consulta falhou antes de concluir. "
            "Os arquivos existentes foram preservados."
        )
        sys.exit(1)

    if not novos_resultados and existentes:
        print(
            f"\nAtenção: a consulta retornou 0 nomeações, mas já existem "
            f"{len(existentes)} registro(s) salvo(s). "
            "Os arquivos existentes foram preservados para evitar perda de dados."
        )
        sys.exit(1)

    resultados, adicionados = mesclar_registros(existentes, novos_resultados)
    preservados = len(resultados) - len(novos_resultados)

    salvar_csv(resultados, ARQUIVO_SAIDA_CSV)
    salvar_json(resultados, ARQUIVO_SAIDA_JSON)
    imprimir_tabela(resultados)

    print(
        f"\nResumo da mesclagem: {len(novos_resultados)} lido(s) nesta coleta, "
        f"{adicionados} novo(s), {max(preservados, 0)} preservado(s) do histórico."
    )
    print("\nArquivos salvos:")
    print(f"  - {ARQUIVO_SAIDA_CSV.name}")
    print(f"  - {ARQUIVO_SAIDA_JSON.name}")


if __name__ == "__main__":
    main()
