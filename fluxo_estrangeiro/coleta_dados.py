"""
Fluxo Estrangeiro de Investimentos na B3 - Coleta de Dados
Coleta o fluxo por tipo de investidor (dadosdemercado.com.br) e as cotações
(Ibovespa e dólar). O histórico é acumulado: os dados novos são somados aos
já salvos, sem apagar o que a página deixou de exibir.
"""

import datetime
import os
import sys
import traceback
from io import StringIO

import pandas as pd
import requests
import yfinance as yf

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PASTA = os.path.join(BASE_DIR, "Dados")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
}


def criar_pasta_dados():
    os.makedirs(PASTA, exist_ok=True)
    return PASTA


def coletar_dados_fluxo():
    url = "https://www.dadosdemercado.com.br/fluxo"
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()

    tabelas = pd.read_html(StringIO(response.text))
    if not tabelas:
        raise ValueError("Nenhuma tabela encontrada na pagina de fluxo")

    def _normaliza(df):
        df = df.copy()
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [str(c[-1]).strip() for c in df.columns]
        else:
            df.columns = [str(c).strip() for c in df.columns]
        return df

    tabelas = [_normaliza(t) for t in tabelas]
    dados = next((t for t in tabelas if "Data" in t.columns), None)
    if dados is None:
        raise KeyError(
            "Nenhuma tabela com coluna 'Data'. Colunas por tabela: "
            f"{[list(t.columns) for t in tabelas]}"
        )

    expected_cols = ["Estrangeiro", "Inst. Financeira", "Pessoa fisica", "Institucional", "Outros"]
    alt_cols = {"Pessoa fisica": "Pessoa física"}

    for col in expected_cols:
        real_col = alt_cols.get(col, col)
        match = next((c for c in dados.columns if c.strip() in (real_col, col)), None)
        if match:
            dados[match] = dados[match].astype(str).str.replace("mi", "", regex=False).str.strip()
        else:
            dados[real_col] = pd.NA

    if "Data" not in dados.columns:
        raise KeyError(f"Coluna 'Data' nao encontrada. Colunas: {list(dados.columns)}")

    dados["Data"] = pd.to_datetime(dados["Data"], dayfirst=True, errors="coerce")
    dados = dados.dropna(subset=["Data"]).sort_values(by="Data")

    float_cols = [c for c in dados.columns if c in
                  ["Estrangeiro", "Inst. Financeira", "Pessoa física", "Institucional", "Outros"]]
    for column in float_cols:
        s = (dados[column].astype(str)
             .str.replace(".", "", regex=False)
             .str.replace(",", ".", regex=False))
        dados[column] = pd.to_numeric(s, errors="coerce")

    return dados


def acumular_historico(novos, caminho):
    """Soma os dados novos ao histórico salvo (data repetida: vale o dado novo)."""
    if os.path.exists(caminho):
        antigo = pd.read_parquet(caminho)
        novos = pd.concat([antigo, novos], ignore_index=True)
    novos = (novos.drop_duplicates(subset="Data", keep="last")
             .sort_values("Data").reset_index(drop=True))
    return novos


def coletar_cotacoes(dados_da_bolsa):
    if dados_da_bolsa["Data"].dropna().empty:
        raise ValueError("dados_da_bolsa nao contem datas validas")

    data_busca = dados_da_bolsa["Data"].dropna().iloc[0] - pd.Timedelta(days=1)

    cotacoes_raw = yf.download(
        ["^BVSP", "BRL=X"], start=data_busca, auto_adjust=False, progress=False
    )

    if "Adj Close" in cotacoes_raw.columns:
        adj = cotacoes_raw["Adj Close"]
    elif "Close" in cotacoes_raw.columns:
        adj = cotacoes_raw["Close"]
    else:
        adj = cotacoes_raw

    cotacoes = adj.reset_index()
    if isinstance(cotacoes.columns, pd.MultiIndex):
        cotacoes.columns = [" ".join(str(s) for s in col).strip() for col in cotacoes.columns]

    cols = cotacoes.columns.tolist()
    rename_map = {cols[0]: "Data"}
    for c in cols[1:]:
        name = str(c)
        if "BVSP" in name:
            rename_map[c] = "Ibovespa"
        elif "BRL" in name:
            rename_map[c] = "Dólar"
    cotacoes = cotacoes.rename(columns=rename_map).dropna(how="all")

    cotacoes["Data"] = pd.to_datetime(cotacoes["Data"], errors="coerce")
    if cotacoes["Data"].dt.tz is not None:
        cotacoes["Data"] = cotacoes["Data"].dt.tz_convert(None)

    print(f"Cotacoes coletadas: {cotacoes.shape}, colunas: {list(cotacoes.columns)}")
    return cotacoes


def main():
    print(f"Iniciando coleta de dados: {datetime.date.today()}")
    pasta = criar_pasta_dados()

    caminho_fluxo = os.path.join(pasta, "dados_da_bolsa.parquet")
    caminho_final = os.path.join(pasta, "dados_da_bolsa_final.parquet")

    dados = acumular_historico(coletar_dados_fluxo(), caminho_fluxo)
    dados.to_parquet(caminho_fluxo)
    print(f"Fluxo salvo: {len(dados)} linhas ({dados['Data'].min():%Y-%m-%d} a {dados['Data'].max():%Y-%m-%d})")

    cotacoes = coletar_cotacoes(dados)
    cotacoes.to_parquet(caminho_final)
    print(f"Cotacoes salvas em {caminho_final}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Erro durante coleta: {e}")
        traceback.print_exc()
        sys.exit(1)
