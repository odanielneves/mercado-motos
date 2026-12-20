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


def empty_state(message: str):
    st.info(message, icon="ℹ️")


fenabrave = load("fenabrave.csv")
trends = load("trends.csv")
juros = load("juros.csv")

# ---------- Barra lateral ----------
st.sidebar.header("Filtros")
st.sidebar.caption("Os filtros afetam apenas as abas de séries mensais.")
if not fenabrave.empty:
    categorias = sorted(fenabrave["categoria"].unique())
    cat_sel = st.sidebar.multiselect("Categoria (Fenabrave)", categorias, default=categorias)
    fenabrave_f = fenabrave[fenabrave["categoria"].isin(cat_sel)]
else:
    fenabrave_f = fenabrave

st.sidebar.divider()
st.sidebar.caption("Fontes: Fenabrave, Google Trends e Banco Central. Atualização manual neste protótipo.")

# ---------- Cabeçalho ----------
st.title("Mercado de motocicletas no Brasil")
st.caption("Protótipo com dados de exemplo onde a série ainda não foi carregada.")

# ---------- Indicadores ----------
col1, col2, col3 = st.columns(3)
if not fenabrave.empty and "eletricas" in fenabrave["categoria"].values:
    e = fenabrave[fenabrave["categoria"] == "eletricas"].sort_values("periodo")
    ultimo = e.iloc[-1]
    anterior = e.iloc[-2] if len(e) > 1 else None
    delta = None
    if anterior is not None and anterior["emplacamentos"]:
        delta = f"{(ultimo['emplacamentos'] / anterior['emplacamentos'] - 1) * 100:.1f}% vs. mês anterior"
    col1.metric("Elétricas emplacadas (último mês)", f"{int(ultimo['emplacamentos']):,}".replace(",", "."), delta)
else:
    col1.metric("Elétricas emplacadas (último mês)", "—")

if not juros.empty:
    j = juros.iloc[-1]
    col2.metric("Taxa de juros, veículos (PF)", f"{j['taxa_pct_ao_ano']}% a.a.")
else:
    col2.metric("Taxa de juros, veículos (PF)", "—")

if not trends.empty:
    col3.metric("Interesse em 'moto elétrica' (último ponto)", int(trends.iloc[-1]["interesse"]))
else:
    col3.metric("Interesse em 'moto elétrica'", "—")

st.divider()

# ---------- Abas ----------
tab_eletricas, tab_trends, tab_credito, tab_fontes = st.tabs(
    ["Motos elétricas", "Interesse de busca", "Crédito", "Fontes e atualização"]
)

with tab_eletricas:
    st.subheader("Emplacamentos de motos elétricas por mês")
    if fenabrave_f.empty:
        empty_state("Sem dados de elétricas carregados.")
    else:
        e = fenabrave_f[fenabrave_f["categoria"] == "eletricas"].sort_values("periodo")
        st.bar_chart(e, x="periodo", y="emplacamentos")
        st.dataframe(e, hide_index=True, use_container_width=True)
        st.download_button("Baixar CSV", e.to_csv(index=False), "eletricas.csv", "text/csv")

with tab_trends:
    st.subheader("Interesse de busca no Brasil (0 a 100)")
    st.caption("Valores relativos ao maior pico do período exportado.")
    if trends.empty:
        empty_state("Exporte os termos do Google Trends e salve em data/trends.csv.")
    else:
        pivot = trends.pivot_table(index="data", columns="termo", values="interesse")
        st.line_chart(pivot)

with tab_credito:
    st.subheader("Taxa média de juros para veículos (pessoa física)")
    if juros.empty:
        empty_state("Sem dados de juros carregados. Previsto: série 20749 do Banco Central.")
    else:
        st.line_chart(juros, x="data", y="taxa_pct_ao_ano")

with tab_fontes:
    st.subheader("Fontes e próximos passos")
    st.markdown(
        """
- **Fenabrave:** emplacamentos mensais (atualização manual a partir do informativo).
- **Google Trends:** exportação manual, com o mesmo conjunto de termos e período.
- **Banco Central (SGS):** juros e crédito para veículos, com coleta automática prevista.
- **Próximo passo:** script de coleta no GitHub Actions para atualizar os CSVs sozinho.
        """
    )
