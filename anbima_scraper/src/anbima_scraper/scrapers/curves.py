"""Curves scrapers for ANBIMA data."""

import logging
from datetime import date, datetime
from pathlib import Path
from typing import List, Optional

import pandas as pd

from ._daily import DailyFileScraper, read_lines, slugify, to_num
from ..utils.calendar import format_date_for_anbima

logger = logging.getLogger(__name__)

CZ_URL = "https://www.anbima.com.br/informacoes/est-termo/CZ-down.asp"


class CurvesScraper(DailyFileScraper):
    """Base scraper for curves data."""

    def _download(self, dt: date) -> List[Path]:  # pragma: no cover
        raise NotImplementedError

    def _parse(self, path: Path) -> Optional[pd.DataFrame]:  # pragma: no cover
        raise NotImplementedError


class CurvaJurosFechamentoScraper(CurvesScraper):
    """Scraper for the ETTJ (term structure) - closing curve.

    Saves the ETTJ vertices: IPCA curve, prefixed curve and implied inflation.
    """

    def __init__(self):
        super().__init__("curva_juros_fechamento")

    def _download(self, dt: date) -> List[Path]:
        path = self.download_dir / f"{dt.strftime('%Y%m%d')}_curva_juros.csv"
        params = {
            "escolha": 2,
            "Dt_Ref": format_date_for_anbima(dt),
            "Dt_Ref_Ver": "20000101",
            "saida": "csv",
            "Idioma": "PT",
        }
        ok = self.http_client.download_file(CZ_URL, path, params)
        return [path] if ok else []

    def _parse(self, path: Path) -> Optional[pd.DataFrame]:
        lines = read_lines(path)
        if not lines:
            return None
        try:
            dt_ref = datetime.strptime(
                lines[0].split(";")[0].strip(), "%d/%m/%Y"
            )
        except ValueError:
            return None

        start = next(
            (i for i, ln in enumerate(lines) if ln.startswith("Vertices;ETTJ IPCA")),
            None,
        )
        if start is None:
            return None

        columns = [slugify(c) for c in lines[start].split(";")]
        rows = []
        for ln in lines[start + 1:]:
            if not ln.strip():
                break
            rows.append(ln.split(";"))
        if not rows:
            return None

        df = pd.DataFrame(rows, columns=columns)
        for col in df.columns:
            df[col] = to_num(df[col].replace("", None))
        df.insert(0, "dt_referencia", dt_ref)
        return df
