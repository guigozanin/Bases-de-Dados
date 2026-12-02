"""
Fluxo Estrangeiro de Investimentos na B3 - Processamento de Dados
Mescla fluxo e cotações e gera as bases acumuladas
(fluxo_completo, fluxo_ano_atual e fluxo_total).
"""

import datetime
import os
import sys
import traceback

import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PASTA = os.path.join(BASE_DIR, "Dados")


def carregar_dados(pasta=PASTA):
    try:
        dados_da_bolsa = pd.read_parquet(os.path.join(pasta, "dados_da_bolsa.parquet"))
        cotacoes = pd.read_parquet(os.path.join(pasta, "dados_da_bolsa_final.parquet"))
        return dados_da_bolsa, cotacoes
    except FileNotFoundError:
        print("Arquivos de dados não encontrados. Execute primeiro coleta_dados.py.")
        return None, None


def _remover_timezone(serie):
    try:
        if serie.dt.tz is not None:
            return serie.dt.tz_localize(None)
    except Exception:
        pass
    return serie


def mesclar_dados(dados_da_bolsa, cotacoes):
    if "Data" not in cotacoes.columns:
        raise KeyError(f"Coluna 'Data' não encontrada em cotacoes: {list(cotacoes.columns)}")

    dados_da_bolsa["Data"] = _remover_timezone(pd.to_datetime(dados_da_bolsa["Data"], errors="coerce"))
    cotacoes["Data"] = _remover_timezone(pd.to_datetime(cotacoes["Data"], errors="coerce"))

    fluxo = pd.merge(cotacoes, dados_da_bolsa, on="Data", how="left")

    if "Dólar" in fluxo.columns:
        fluxo["Dólar"] = fluxo["Dólar"].ffill().bfill()

    fluxo.dropna(subset=["Ibovespa", "Estrangeiro"], inplace=True)
    fluxo["Estrangeiro_em_dolar"] = fluxo["Estrangeiro"] / fluxo["Dólar"]
    return fluxo


def calcular_fluxo_acumulado(dados_fluxo, ano_filtro=None):
    d = dados_fluxo[dados_fluxo["Data"].dt.year == ano_filtro] if ano_filtro else dados_fluxo

    acumulado = pd.concat([
        d["Data"],
        d["Ibovespa"],
        d["Estrangeiro"].cumsum(),
        d["Estrangeiro_em_dolar"].cumsum(),
    ], axis=1)
    acumulado.columns = ["Data", "Ibovespa", "Estrangeiro", "Estrangeiro_em_dolar"]
    return acumulado.dropna()


def processar_dados_para_analise():
    dados_da_bolsa, cotacoes = carregar_dados()
    if dados_da_bolsa is None:
        return None

    fluxo_completo = mesclar_dados(dados_da_bolsa, cotacoes)
    fluxo_completo.to_parquet(os.path.join(PASTA, "fluxo_completo.parquet"))

    fluxo_ano_atual = calcular_fluxo_acumulado(fluxo_completo, datetime.datetime.now().year)
    fluxo_ano_atual.to_parquet(os.path.join(PASTA, "fluxo_ano_atual.parquet"))

    fluxo_total = calcular_fluxo_acumulado(fluxo_completo)
    fluxo_total.to_parquet(os.path.join(PASTA, "fluxo_total.parquet"))

    return fluxo_ano_atual


if __name__ == "__main__":
    print(f"Iniciando processamento de dados: {datetime.date.today()}")
    try:
        fluxo_atual = processar_dados_para_analise()
    except Exception as e:
        print(f"Erro no processamento: {e}")
        traceback.print_exc()
        sys.exit(1)

    if fluxo_atual is None:
        sys.exit(1)
    print("Processamento de dados concluído com sucesso!")
    print(f"Últimos registros do ano atual:\n{fluxo_atual.tail()}")
