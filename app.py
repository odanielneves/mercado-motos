import pandas as pd
import streamlit as st
from pathlib import Path

st.set_page_config(page_title="Mercado de Motos", page_icon="🏍️", layout="wide")

DATA = Path(__file__).parent / "data"


@st.cache_data(ttl=3600)
def load(name: str) -> pd.DataFrame:
    path = DATA / name
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    return pd.read_csv(path)


def ultimos(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Mantém apenas os últimos n períodos (coluna 'periodo' ou 'data')."""
    if df.empty:
        return df
    col = "periodo" if "periodo" in df.columns else "data"
    periodos = sorted(df[col].astype(str).unique())
    return df[df[col].astype(str).isin(periodos[-n:])]


def ultimo_valor(df: pd.DataFrame, valor: str, col: str = "periodo"):
    """Retorna (último, anterior) de uma coluna, ordenados pelo período."""
    if df.empty:
        return None, None
    df = df.sort_values(col)
    ult = df.iloc[-1][valor]
    ant = df.iloc[-2][valor] if len(df) > 1 else None
    return ult, ant


def variacao(ult, ant):
    if ult is None or ant in (None, 0) or pd.isna(ant):
        return None
    return f"{(ult / ant - 1) * 100:+.1f}% vs. anterior".replace(".", ",")


def inteiro(v) -> str:
    return "—" if v is None or pd.isna(v) else f"{int(v):,}".replace(",", ".")


def decimal(v, casas=2) -> str:
    return "—" if v is None or pd.isna(v) else f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ---------- Dados ----------
fenabrave = load("fenabrave.csv")
trends = load("trends.csv")
juros = load("juros.csv")
indic = load("indicadores.csv")
comex = load("comex_motos.csv")
caged = load("caged_motofretista.csv")

# ---------- Barra lateral ----------
st.sidebar.header("Filtros")
meses = st.sidebar.slider("Meses exibidos nos gráficos", 3, 60, 24)
st.sidebar.divider()
ultima = max([str(d["periodo"].max()) for d in [fenabrave, comex, caged] if not d.empty] or ["—"])
st.sidebar.caption(f"Último período com dado de emplacamento/importação: **{ultima}**")
st.sidebar.caption("Fontes: Fenabrave, Comex Stat (MDIC), Novo CAGED (MTE), Banco Central, Google Trends.")

# ---------- Cabeçalho ----------
st.title("Mercado de motocicletas no Brasil")
st.caption("Painel automatizado. Valores de emplacamento são mensais, com defasagem de publicação.")

# ---------- Indicadores: linha 1 ----------
c1, c2, c3, c4 = st.columns(4)

eletricas = fenabrave[fenabrave["categoria"] == "eletricas"] if not fenabrave.empty else fenabrave
u, a = ultimo_valor(eletricas, "emplacamentos")
c1.metric("Elétricas emplacadas (último mês)", inteiro(u), variacao(u, a))

imp = comex[comex["categoria"] == "moto_eletrica"] if not comex.empty else comex
u, a = ultimo_valor(imp, "fob_usd")
c2.metric("Importação de elétricas (US$ FOB, último mês)", inteiro(u), variacao(u, a))

u, a = ultimo_valor(caged, "saldo")
c3.metric("Saldo de motofretistas (CAGED, último mês)", inteiro(u), variacao(u, a))

dolar = indic[indic["serie"] == "cambio_dolar_venda"] if not indic.empty else indic
u, a = ultimo_valor(dolar, "valor", "data")
c4.metric("Dólar médio do mês (R$)", decimal(u, 2), variacao(u, a))

# ---------- Indicadores: linha 2 ----------
d1, d2, d3 = st.columns(3)

conf = indic[indic["serie"] == "confianca_consumidor"] if not indic.empty else indic
u, a = ultimo_valor(conf, "valor", "data")
d1.metric("Confiança do consumidor (FGV)", decimal(u, 1), variacao(u, a))

u, a = ultimo_valor(juros, "taxa_pct_ao_ano", "data")
d2.metric("Juros para veículos, pessoa física (% a.a.)", decimal(u, 2), variacao(u, a))

if not trends.empty:
    u, _ = ultimo_valor(trends[trends["termo"] == "moto elétrica"], "interesse", "data") if "moto elétrica" in set(trends["termo"]) else (None, None)
    d3.metric("Interesse em 'moto elétrica' (Trends)", inteiro(u))
else:
    d3.metric("Interesse em 'moto elétrica' (Trends)", "—")

st.divider()

# ---------- Abas ----------
tab_eletricas, tab_import, tab_caged, tab_economia, tab_busca, tab_fontes = st.tabs(
    ["Motos elétricas", "Importação", "Demanda (CAGED)", "Economia", "Busca", "Fontes"]
)

with tab_eletricas:
    st.subheader("Emplacamentos de motos elétricas por mês (Fenabrave)")
    if eletricas.empty:
        st.info("Sem dados de emplacamento carregados.")
    else:
        e = ultimos(eletricas, meses).sort_values("periodo")
        st.bar_chart(e, x="periodo", y="emplacamentos")
        st.download_button("Baixar CSV", e.to_csv(index=False), "eletricas.csv", "text/csv")

with tab_import:
    st.subheader("Importação de motos por NCM (US$ FOB)")
    if comex.empty:
        st.info("Sem dados do Comex Stat carregados.")
    else:
        c = ultimos(comex, meses)
        pivot = c.pivot_table(index="periodo", columns="categoria", values="fob_usd", aggfunc="sum").sort_index()
        st.line_chart(pivot)
        st.caption("Ciclomotor a combustão: NCM 8711.10. Moto elétrica: NCM 8711.60.")
        st.subheader("Peso importado (kg)")
        pivot_kg = c.pivot_table(index="periodo", columns="categoria", values="kg", aggfunc="sum").sort_index()
        st.bar_chart(pivot_kg)

with tab_caged:
    st.subheader("Admissões, desligamentos e saldo de motofretistas (CBO 5191-10)")
    if caged.empty:
        st.info("Sem dados do CAGED carregados.")
    else:
        k = ultimos(caged, meses).sort_values("periodo")
        st.bar_chart(k, x="periodo", y="saldo")
        st.line_chart(k, x="periodo", y=["admissoes", "desligamentos"])
        st.caption("Vínculos formais apenas. Entregadores autônomos (aplicativos) não aparecem no CAGED.")

with tab_economia:
    st.subheader("Juros, câmbio e confiança")
    if not juros.empty:
        st.markdown("**Juros para veículos, pessoa física (% a.a.)**")
        st.line_chart(ultimos(juros, meses), x="data", y="taxa_pct_ao_ano")
    if not dolar.empty:
        st.markdown("**Dólar comercial, venda (média mensal, R$)**")
        st.line_chart(ultimos(dolar, meses), x="data", y="valor")
    if not conf.empty:
        st.markdown("**Confiança do consumidor (FGV)**")
        st.line_chart(ultimos(conf, meses), x="data", y="valor")
    if juros.empty and dolar.empty and conf.empty:
        st.info("Sem dados econômicos carregados.")

with tab_busca:
    st.subheader("Interesse de busca no Brasil (Google Trends, 0 a 100)")
    st.caption("Valores relativos ao maior pico do período exportado.")
    if trends.empty:
        st.info("Exporte os termos do Google Trends e salve em data/trends.csv.")
    else:
        pivot = trends.pivot_table(index="data", columns="termo", values="interesse")
        st.line_chart(pivot)

with tab_fontes:
    st.subheader("Fontes e atualização")
    st.markdown(
        """
- **Fenabrave:** emplacamentos mensais. Atualização manual a partir do informativo.
- **Comex Stat (MDIC):** importações por NCM. Coleta automática mensal.
- **Novo CAGED (MTE):** admissões e desligamentos por CBO. Coleta automática mensal, com defasagem de publicação.
- **Banco Central (SGS):** juros, câmbio e confiança do consumidor (FGV). Coleta automática mensal.
- **Google Trends:** exportação manual, com o mesmo conjunto de termos e período.
        """
    )
