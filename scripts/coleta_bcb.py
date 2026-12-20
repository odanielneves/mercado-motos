"""Coleta séries do Banco Central (SGS) e grava em data/juros.csv.

Usa apenas a biblioteca padrão do Python, então não precisa de instalação extra.
Roda pelo GitHub Actions, mas também pode ser executado localmente:

    python scripts/coleta_bcb.py
"""

import csv
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

# Série do Banco Central -> nome interno usado no painel.
# Confirme a unidade da série (% ao ano) na página do dataset antes de publicar.
SERIES = {
    "20749": "juros_veiculos_pf",
}

API = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados?formato=json&dataInicial={inicio}"
SAIDA = Path(__file__).resolve().parent.parent / "data" / "juros.csv"
DATA_INICIAL = "01/01/2021"  # início do histórico que queremos manter


def baixar(codigo: str) -> list[dict]:
    url = API.format(codigo=codigo, inicio=DATA_INICIAL)
    with urllib.request.urlopen(url, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def para_periodo(data_br: str) -> str:
    """Converte dd/mm/aaaa para AAAA-MM."""
    dia, mes, ano = data_br.split("/")
    return f"{ano}-{mes}"


def main() -> int:
    linhas = []
    for codigo, nome in SERIES.items():
        registros = baixar(codigo)
        if not registros:
            print(f"Série {codigo} veio vazia.", file=sys.stderr)
            return 1
        for r in registros:
            valor = r["valor"].replace(",", ".")
            linhas.append({
                "data": para_periodo(r["data"]),
                "serie": nome,
                "taxa_pct_ao_ano": valor,
            })

    # Mantém um registro por período e série (o último valor publicado no mês).
    unicas = {(l["data"], l["serie"]): l for l in linhas}
    linhas = sorted(unicas.values(), key=lambda l: (l["serie"], l["data"]))

    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    with SAIDA.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["data", "serie", "taxa_pct_ao_ano"])
        writer.writeheader()
        writer.writerows(linhas)

    print(f"{len(linhas)} linhas gravadas em {SAIDA} em {date.today().isoformat()}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
