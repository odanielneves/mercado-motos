"""Coleta motos (Comex Stat) e motofretistas (Novo CAGED) e grava em data/.

- data/comex_motos.csv: importação mensal por NCM (ciclomotor a combustão e elétrica).
- data/caged_motofretista.csv: admissões, desligamentos e saldo mensal da CBO 5191-10.

Uso:
    python scripts/coleta_mdic_mte.py                # últimos 3 meses (rotina mensal)
    python scripts/coleta_mdic_mte.py 2024-01 2026-10  # intervalo (carga inicial)
"""

import csv
import ftplib
import json
import subprocess
import sys
import tempfile
import unicodedata
import urllib.request
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent / "data"

# ---- Comex Stat -------------------------------------------------------------
COMEX_URL = "https://api-comexstat.mdic.gov.br/general"
NCMS = {"87111000": "ciclomotor_combustao", "87116000": "moto_eletrica"}

# ---- CAGED ------------------------------------------------------------------
FTP_HOST = "ftp.mtps.gov.br"
FTP_BASE = "/pdet/microdados/"
CBO_MOTOFRETISTA = "519110"  # CBO 5191-10


def meses_padrao(n: int = 3) -> list[str]:
    hoje = date.today()
    ano, mes = hoje.year, hoje.month
    periodos = []
    for _ in range(n):
        mes -= 1
        if mes == 0:
            mes, ano = 12, ano - 1
        periodos.insert(0, f"{ano}-{mes:02d}")
    return periodos


def intervalo(inicio: str, fim: str) -> list[str]:
    a, b = [int(x) for x in inicio.split("-")], [int(x) for x in fim.split("-")]
    periodos, ano, mes = [], a[0], a[1]
    while (ano, mes) <= (b[0], b[1]):
        periodos.append(f"{ano}-{mes:02d}")
        mes += 1
        if mes == 13:
            mes, ano = 1, ano + 1
    return periodos


def normaliza(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.lower().replace(" ", "").replace("_", "")


# ---------------------------------------------------------------------------
# Comex Stat
# ---------------------------------------------------------------------------
def coletar_comex(inicio: str, fim: str) -> list[dict]:
    corpo = {
        "flow": "import",
        "monthDetail": True,
        "period": {"from": inicio, "to": fim},
        "filters": [{"filter": "ncm", "values": list(NCMS.keys())}],
        "details": ["ncm"],
        "metrics": ["metricFOB", "metricKG"],
        "language": "pt",
    }
    req = urllib.request.Request(
        COMEX_URL,
        data=json.dumps(corpo).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            dados = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as erro:
        raise RuntimeError(f"Comex Stat respondeu {erro.code}: {erro.read()[:500]!r}")

    print("Resposta Comex (início):", str(dados)[:800])
    registros = dados.get("data", {}).get("list") if isinstance(dados.get("data"), dict) else dados.get("data")
    if registros is None:
        raise RuntimeError(f"Formato inesperado do Comex Stat: {str(dados)[:500]}")

    linhas = []
    for r in registros:
        ncm = str(r.get("ncm", ""))
        if ncm not in NCMS:
            continue
        linhas.append({
            "periodo": f"{r['year']}-{int(r['month']):02d}" if "year" in r else str(r.get("monthNumber", "")),
            "ncm": ncm,
            "categoria": NCMS[ncm],
            "fob_usd": r.get("metricFOB", ""),
            "kg": r.get("metricKG", ""),
        })
    return linhas


# ---------------------------------------------------------------------------
# CAGED
# ---------------------------------------------------------------------------
def localizar_arquivo(ftp: ftplib.FTP, nome: str, caminho: str = "", profundidade: int = 0):
    """Procura o arquivo em subpastas (até 3 níveis) a partir de FTP_BASE."""
    ftp.cwd(caminho or FTP_BASE)
    itens = ftp.nlst()
    if nome in itens:
        return f"{caminho or FTP_BASE}{nome}"
    if profundidade >= 3:
        return None
    for item in itens:
        if "." in item:
            continue
        achado = localizar_arquivo(ftp, nome, f"{caminho or FTP_BASE}{item}/", profundidade + 1)
        if achado:
            return achado
        ftp.cwd(caminho or FTP_BASE)
    return None


def baixar_caged(periodo: str) -> list[dict]:
    aaaamm = periodo.replace("-", "")
    nome = f"CAGEDMOV{aaaamm}.7z"
    ftp = ftplib.FTP(FTP_HOST, timeout=300)
    ftp.login()
    caminho = localizar_arquivo(ftp, nome)
    if not caminho:
        ftp.quit()
        raise RuntimeError(f"Arquivo {nome} não encontrado no FTP.")

    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / nome
        with local.open("wb") as f:
            ftp.retrbinary(f"RETR {caminho}", f.write)
        ftp.quit()

        proc = subprocess.Popen(["7z", "x", "-so", str(local)], stdout=subprocess.PIPE)
        leitor = csv.reader(
            (linha.decode("latin-1") for linha in proc.stdout),
            delimiter=";",
        )
        cabecalho = [normaliza(c) for c in next(leitor)]
        try:
            i_cbo = next(i for i, c in enumerate(cabecalho) if c.startswith("cbo2002"))
            i_saldo = next(i for i, c in enumerate(cabecalho) if c.startswith("saldomovimentacao"))
        except StopIteration:
            raise RuntimeError(f"Colunas esperadas não encontradas: {cabecalho}")

        admissoes = desligamentos = 0
        for linha in leitor:
            if len(linha) <= max(i_cbo, i_saldo):
                continue
            if not linha[i_cbo].strip().startswith(CBO_MOTOFRETISTA):
                continue
            saldo = int(linha[i_saldo])
            if saldo > 0:
                admissoes += 1
            elif saldo < 0:
                desligamentos += 1
        proc.wait()
        if proc.returncode != 0:
            raise RuntimeError(f"Falha ao extrair {nome} (7z código {proc.returncode}).")

    return [{"periodo": periodo, "admissoes": admissoes,
             "desligamentos": desligamentos, "saldo": admissoes - desligamentos}]


# ---------------------------------------------------------------------------
def atualizar_csv(caminho: Path, campos: list[str], novas: list[dict], chave: list[str]):
    existentes = {}
    if caminho.exists():
        with caminho.open(encoding="utf-8") as f:
            for linha in csv.DictReader(f):
                existentes[tuple(linha[c] for c in chave)] = linha
    for linha in novas:
        existentes[tuple(str(linha[c]) for c in chave)] = {c: linha[c] for c in campos}
    ordenadas = [existentes[k] for k in sorted(existentes)]
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=campos)
        writer.writeheader()
        writer.writerows(ordenadas)


def main() -> int:
    if len(sys.argv) == 3:
        periodos = intervalo(sys.argv[1], sys.argv[2])
    else:
        periodos = meses_padrao()
    print(f"Períodos: {periodos[0]} a {periodos[-1]}")

    erros = []
    try:
        comex = coletar_comex(periodos[0], periodos[-1])
        atualizar_csv(RAIZ / "comex_motos.csv",
                      ["periodo", "ncm", "categoria", "fob_usd", "kg"],
                      comex, ["periodo", "ncm"])
        print(f"Comex Stat: {len(comex)} linhas.")
    except Exception as e:
        erros.append(f"Comex Stat: {e}")

    for p in periodos:
        try:
            caged = baixar_caged(p)
            atualizar_csv(RAIZ / "caged_motofretista.csv",
                          ["periodo", "admissoes", "desligamentos", "saldo"],
                          caged, ["periodo"])
            print(f"CAGED {p}: ok.")
        except Exception as e:
            erros.append(f"CAGED {p}: {e}")

    for erro in erros:
        print(f"ERRO {erro}", file=sys.stderr)
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
