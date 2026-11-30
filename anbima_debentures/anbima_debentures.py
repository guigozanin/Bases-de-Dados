#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Baixa diariamente a base de debêntures (mercado secundário) da ANBIMA,
salva cada dia em .xlsx e .parquet e atualiza a base consolidada
(Excel + Parquet) de forma incremental.
Ref.: https://github.com/royopa/anbima_scraper
"""

import datetime
import os
import random
from io import StringIO

import pandas as pd
import requests
from tqdm import tqdm

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PATH_DIARIOS = os.path.join(BASE_DIR, "downloads")
PATH_BASES = os.path.join(BASE_DIR, "bases")
PATH_CONSOLIDADO = os.path.join(PATH_BASES, "debentures_base")  # sem extensão

URL = "https://www.anbima.com.br/informacoes/merc-sec-debentures/arqs/db"
DIAS_JANELA = 10  # dias corridos olhados para trás

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Safari/605.1.15",
]


def baixar_dia(dt_ref):
    """Retorna DataFrame do dia ou None se não houver dados."""
    url = f"{URL}{dt_ref.strftime('%y%m%d')}.txt"
    try:
        resp = requests.get(
            url, headers={"User-Agent": random.choice(USER_AGENTS)}, timeout=60
        )
    except requests.RequestException as e:
        print(f"{dt_ref} -> Falha de conexão: {e}")
        return None

    if resp.status_code != 200:
        print(f"{url} -> Erro {resp.status_code}")
        return None

    content = resp.content.decode("latin1", errors="ignore")
    first_line = content.splitlines()[0] if content.strip() else ""
    if (
        not content.strip()
        or "Não há dados disponíveis" in first_line
        or "error" in first_line.lower()
        or "<" in first_line
    ):
        print(f"{dt_ref} -> Sem dados disponíveis.")
        return None

    df = pd.read_csv(
        StringIO(content), sep="@", skiprows=2, encoding="latin1", on_bad_lines="skip"
    )
    df.dropna(how="all", inplace=True)
    if df.empty:
        print(f"{dt_ref} -> Arquivo sem registros válidos.")
        return None

    df.insert(0, "dt_referencia", dt_ref.strftime("%Y-%m-%d"))
    return df


def padronizar_tipos(df):
    """Converte colunas object para string (evita erro de tipos mistos no Parquet)."""
    df = df.copy()
    for col in df.select_dtypes(include="object").columns:
        df[col] = df[col].astype("string")
    return df


def salvar_dia(df, dt_ref):
    nome = dt_ref.strftime("%y%m%d")
    df.to_excel(
        os.path.join(PATH_DIARIOS, f"{nome}.xlsx"), index=False, sheet_name="Debentures"
    )
    padronizar_tipos(df).to_parquet(
        os.path.join(PATH_DIARIOS, f"{nome}.parquet"), index=False
    )


def atualizar_consolidado(novos):
    """Adiciona os novos dias à base consolidada existente (substituindo datas repetidas)."""
    path_parquet = PATH_CONSOLIDADO + ".parquet"
    path_xlsx = PATH_CONSOLIDADO + ".xlsx"

    novos = padronizar_tipos(pd.concat(novos, ignore_index=True))

    if os.path.exists(path_parquet):
        base = pd.read_parquet(path_parquet)
        base = base[~base["dt_referencia"].isin(novos["dt_referencia"].unique())]
        df = pd.concat([base, novos], ignore_index=True)
    else:
        df = novos

    df = padronizar_tipos(df).drop_duplicates()
    df.sort_values(by="dt_referencia", inplace=True, kind="stable")
    df.reset_index(drop=True, inplace=True)

    df.to_parquet(path_parquet, index=False)
    with pd.ExcelWriter(path_xlsx, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Base_Consolidada")

    print(f"Consolidado atualizado: {len(df)} linhas "
          f"({df['dt_referencia'].min()} a {df['dt_referencia'].max()})")


def main():
    os.makedirs(PATH_DIARIOS, exist_ok=True)
    os.makedirs(PATH_BASES, exist_ok=True)

    hoje = datetime.date.today()
    # Janela em dias corridos (~6 dias úteis). Feriados são tratados pelo
    # retorno da ANBIMA (404/sem dados), sem depender de calendário.
    datas = [hoje - datetime.timedelta(days=i) for i in range(DIAS_JANELA, -1, -1)]

    novos = []
    for dt_ref in tqdm(datas, desc="Baixando"):
        if dt_ref.weekday() >= 5:  # sábado/domingo
            continue
        arquivo = os.path.join(PATH_DIARIOS, f"{dt_ref.strftime('%y%m%d')}.parquet")
        if os.path.exists(arquivo):
            continue
        df = baixar_dia(dt_ref)
        if df is not None:
            salvar_dia(df, dt_ref)
            novos.append(df)
            print(f"Salvo: {dt_ref}")

    if novos:
        atualizar_consolidado(novos)
    else:
        print("Nenhum dado novo; consolidado mantido.")


if __name__ == "__main__":
    main()
