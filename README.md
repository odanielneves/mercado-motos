# Mercado de motos: painel

Painel em Streamlit com dados de emplacamento de motos elétricas (Fenabrave), interesse de busca (Google Trends) e crédito (Banco Central).

## Rodar localmente

```
pip install -r requirements.txt
streamlit run app.py
```

## Atualizar dados

- `data/fenabrave.csv`: `periodo,categoria,emplacamentos` (período AAAA-MM). Atualização manual a partir do informativo mensal.
- `data/trends.csv`: `data,termo,interesse`. Exportação manual do Google Trends, sempre com o mesmo conjunto de termos e período.
- `data/juros.csv`: `data,serie,taxa_pct_ao_ano`. Previsto para coleta automática (série 20749, Banco Central).

## Status

Protótipo. Coleta automática pelo GitHub Actions ainda não implementada.
