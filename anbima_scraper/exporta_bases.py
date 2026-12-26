"""Coleta os dados da ANBIMA e acumula o histórico em bases/ (xlsx e parquet)."""

import logging
import sys
from pathlib import Path

import pandas as pd

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA / "src"))

from anbima_scraper import ANBIMAScraper  # noqa: E402
from anbima_scraper.config.settings import FILE_PATHS  # noqa: E402
from anbima_scraper.scrapers._daily import to_num  # noqa: E402

BASES = PASTA / "bases"

# base -> colunas que identificam um registro (debêntures fica de fora)
CHAVES = {
    "indicators": ["data_referencia", "indice"],
    "idka": ["dt_referencia", "no_indice"],
    "ima_carteiras": ["dt_referencia", "no_indice", "codigo_isin"],
    "ima_quadro_resumo": ["dt_referencia", "no_indice"],
    "curva_juros_fechamento": ["dt_referencia", "vertices"],
}


def padroniza(nome: str, df: pd.DataFrame) -> pd.DataFrame:
    """Converte o CSV (lido como texto) para os tipos corretos."""
    texto = {
        "indice", "descricao", "no_indexador", "no_indice", "titulos",
        "codigo_selic", "codigo_isin", "data_de_vencimento",
    }
    datas = {"dt_referencia", "data_referencia", "data_captura"}
    for col in df.columns:
        if col in datas:
            df[col] = pd.to_datetime(df[col])
        elif col not in texto:
            # o idka vem com números no formato brasileiro
            df[col] = (
                to_num(df[col]) if nome == "idka"
                else pd.to_numeric(df[col], errors="coerce")
            )
    return df


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    BASES.mkdir(exist_ok=True)
    scraper = ANBIMAScraper()
    falhas = []

    for nome, chaves in CHAVES.items():
        csv = FILE_PATHS[nome]
        csv.unlink(missing_ok=True)  # o histórico fica no parquet
        if not scraper.run_scraper(nome, force_update=True) or not csv.exists():
            falhas.append(nome)
            continue

        df = padroniza(nome, pd.read_csv(csv, sep=";", dtype=str))
        parquet = BASES / f"{nome}.parquet"
        if parquet.exists():
            df = pd.concat([pd.read_parquet(parquet), df], ignore_index=True)
        df = df.drop_duplicates(subset=chaves, keep="last")
        df = df.sort_values(chaves).reset_index(drop=True)

        df.to_parquet(parquet, index=False)
        df.to_excel(BASES / f"{nome}.xlsx", index=False)
        print(f"{nome}: {len(df)} registros, até {df[chaves[0]].max():%Y-%m-%d}")

    if falhas:
        print("Falharam:", ", ".join(falhas))
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
