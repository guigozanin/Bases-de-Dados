"""IMA scrapers for ANBIMA data."""

import logging
from datetime import date
from io import StringIO
from pathlib import Path
from typing import List, Optional

import pandas as pd

from ._daily import DailyFileScraper, read_lines, slugify, to_num
from ..utils.calendar import format_date_for_anbima

logger = logging.getLogger(__name__)

QUADRO_RESUMO_URL = "https://www.anbima.com.br/informacoes/ima/IMA-geral-down.asp"
CARTEIRA_URL = "https://www.anbima.com.br/informacoes/ima/ima-carteira-down.asp"

CARTEIRAS = [
    "irf-m", "irf-m 1", "irf-m 1+",
    "ima-b", "ima-b 5", "ima-b 5+",
    "ima-c", "ima-s", "ima-geral", "ima-geral ex-c",
]

TEXT_COLUMNS = {"no_indice", "titulos", "codigo_selic", "codigo_isin"}


def _table_from_lines(lines: List[str]) -> Optional[pd.DataFrame]:
    """Build a DataFrame from CSV lines (first line is the header)."""
    lines = [ln for ln in lines if ln.strip()]
    if len(lines) < 2:
        return None
    df = pd.read_csv(
        StringIO("\n".join(lines)), sep=";", dtype=str, index_col=False
    )
    df.columns = [slugify(c) for c in df.columns]
    return df


def _finish(df: pd.DataFrame, date_col: str) -> pd.DataFrame:
    """Parse the date column and numeric columns of a table."""
    df = df.rename(columns={date_col: "dt_referencia"})
    df["dt_referencia"] = pd.to_datetime(
        df["dt_referencia"], format="%d/%m/%Y", errors="coerce"
    )
    df = df.dropna(subset=["dt_referencia"])
    for col in df.columns:
        if col in TEXT_COLUMNS or col in ("dt_referencia", "data_de_vencimento"):
            continue
        df[col] = to_num(df[col])
    return df


class IMAScraper(DailyFileScraper):
    """Base scraper for IMA data."""

    def _download(self, dt: date) -> List[Path]:  # pragma: no cover
        raise NotImplementedError

    def _parse(self, path: Path) -> Optional[pd.DataFrame]:  # pragma: no cover
        raise NotImplementedError


class IMACarteirasScraper(IMAScraper):
    """Scraper for the theoretical portfolios of the IMA family."""

    def __init__(self):
        super().__init__("ima_carteiras")

    def _download(self, dt: date) -> List[Path]:
        files = []
        for carteira in CARTEIRAS:
            slug = carteira.replace(" ", "_").replace("+", "mais")
            path = self.download_dir / f"{dt.strftime('%Y%m%d')}_{slug}.csv"
            params = {
                "Titulo_1": "indice",
                "Indice": carteira,
                "Consulta_1": "Ambos",
                "Dt_Ref": format_date_for_anbima(dt),
                "DataIni": format_date_for_anbima(dt),
                "DataFim": format_date_for_anbima(dt),
                "Consulta": "Ambos",
                "saida": "csv",
                "Idioma": "PT",
            }
            if self.http_client.download_file(CARTEIRA_URL, path, params):
                files.append(path)
        return files

    def _parse(self, path: Path) -> Optional[pd.DataFrame]:
        lines = read_lines(path)
        # find the "Composição de Carteira" block
        start = next(
            (i for i, ln in enumerate(lines)
             if ln.startswith("Composição de Carteira")), None
        )
        if start is None:
            return None
        carteira = lines[start].split("-", 1)[-1].strip().lower()
        block = []
        for ln in lines[start + 1:]:
            if not ln.strip():
                break
            block.append(ln)
        df = _table_from_lines(block)
        if df is None:
            return None
        df = _finish(df, df.columns[0])
        df.insert(1, "no_indice", carteira)
        return df


class IMAQuadroResumoScraper(IMAScraper):
    """Scraper for the IMA summary table (quadro-resumo)."""

    def __init__(self):
        super().__init__("ima_quadro_resumo")

    def _download(self, dt: date) -> List[Path]:
        path = self.download_dir / f"{dt.strftime('%Y%m%d')}_ima_quadro_resumo.csv"
        params = {
            "Titulo_1": "quadro-resumo",
            "Consulta_1": "Ambos",
            "Dt_Ref": format_date_for_anbima(dt),
            "DataIni": format_date_for_anbima(dt),
            "DataFim": format_date_for_anbima(dt),
            "Indice": "quadro-resumo",
            "Consulta": "Ambos",
            "saida": "csv",
            "Idioma": "PT",
        }
        ok = self.http_client.download_file(QUADRO_RESUMO_URL, path, params)
        return [path] if ok else []

    def _parse(self, path: Path) -> Optional[pd.DataFrame]:
        lines = read_lines(path)
        if not lines or "QUADRO-RESUMO" not in lines[0].upper():
            return None
        df = _table_from_lines(lines[1:])
        if df is None:
            return None
        df = df.rename(columns={"indice": "no_indice"})
        return _finish(df, "data_de_referencia")
