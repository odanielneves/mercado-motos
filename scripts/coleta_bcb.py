"""Coleta séries do Banco Central (SGS) e grava em data/.

- data/juros.csv: séries mensais de juros (usado pelo painel).
- data/indicadores.csv: séries de câmbio e confiança, uma linha por mês.

Usa apenas a biblioteca padrão do Python. Roda pelo GitHub Actions
ou localmente:  python scripts/coleta_bcb.py
"""

import csv
import json
import sys
import urllib.request
from collections import defaultdict
from datetime import date
from pathlib import Path

API = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados?formato=json&dataInicial={inicio}"
DATA_INICIAL = "01/01/2021"
RAIZ = Path(__file__).resolve().parent.parent / "data"

# Juros mensais: código SGS -> nome interno. Unidade: % ao ano.
JUROS = {"20749": "juros_veiculos_pf"}

# Indicadores: código SGS -> (nome, agregação mensal).
# "media" = média dos valores diários do mês; "ultimo" = último valor publicado no mês.
INDICADORES = {
    "1": ("cambio_dolar_venda", "media"),        # dólar comercial, venda (diário)
    "4393": ("confianca_consumidor", "ultimo"),  # FGV, confiança do consumidor (mensal)
}


def baixar(codigo: str) -> list[dict]:
    url = API.format(codigo=codigo, inicio=DATA_INICIAL)
    with urllib.request.urlopen(url, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def para_float(valor: str) -> float:
    return float(valor.replace(",", "."))


def para_periodo(data_br: str) -> str:
    dia, mes, ano = data_br.split("/")
    return f"{ano}-{mes}"


def coletar_juros() -> list[dict]:
    linhas = []
    for codigo, nome in JUROS.items():
        registros = baixar(codigo)
        if not registros:
            raise RuntimeError(f"Série {codigo} veio vazia.")
        unicas = {}
        for r in registros:
            unicas[para_periodo(r["data"])] = para_float(r["valor"])
        for periodo in sorted(unicas):
            linhas.append({"data": periodo, "serie": nome, "taxa_pct_ao_ano": unicas[periodo]})
    return linhas


def coletar_indicadores() -> list[dict]:
    linhas = []
    for codigo, (nome, agregacao) in INDICADORES.items():
        registros = baixar(codigo)
        if not registros:
            raise RuntimeError(f"Série {codigo} veio vazia.")
        por_mes = defaultdict(list)
        for r in registros:
            por_mes[para_periodo(r["data"])].append(para_float(r["valor"]))
        for periodo in sorted(por_mes):
            valores = por_mes[periodo]
            valor = sum(valores) / len(valores) if agregacao == "media" else valores[-1]
            linhas.append({"data": periodo, "serie": nome, "valor": round(valor, 4)})
    return linhas


def gravar(caminho: Path, campos: list[str], linhas: list[dict]):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=campos)
        writer.writeheader()
        writer.writerows(linhas)


def main() -> int:
    try:
        juros = coletar_juros()
        indicadores = coletar_indicadores()
    except Exception as erro:
        print(f"Falha na coleta: {erro}", file=sys.stderr)
        return 1

    gravar(RAIZ / "juros.csv", ["data", "serie", "taxa_pct_ao_ano"], juros)
    gravar(RAIZ / "indicadores.csv", ["data", "serie", "valor"], indicadores)
    print(f"{len(juros)} linhas de juros e {len(indicadores)} de indicadores em {date.today().isoformat()}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
