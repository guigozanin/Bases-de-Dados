"""Debentures scraper for ANBIMA data (secondary market)."""

import logging
from datetime import date
from io import StringIO
from pathlib import Path
from typing import List, Optional

import pandas as pd

from ._daily import DailyFileScraper, read_lines, slugify, to_num

logger = logging.getLogger(__name__)

DEBENTURES_URL = "https://www.anbima.com.br/informacoes/merc-sec-debentures/arqs/db"

TEXT_COLUMNS = {
    "codigo", "nome", "repac_venc", "indice_correcao", "referencia_ntn_b",
}


class DebenturesScraper(DailyFileScraper):
    """Scraper for debentures secondary market data."""

    def __init__(self):
        super().__init__("debentures")

    def _download(self, dt: date) -> List[Path]:
        path = self.download_dir / f"{dt.strftime('%y%m%d')}.txt"
        url = f"{DEBENTURES_URL}{dt.strftime('%y%m%d')}.txt"
        ok = self.http_client.download_file(url, path)
        if ok:
            path.with_suffix(".date").write_text(dt.isoformat())
        return [path] if ok else []

    def _parse(self, path: Path) -> Optional[pd.DataFrame]:
        date_file = path.with_suffix(".date")
        if not date_file.exists():
            return None
        dt = date.fromisoformat(date_file.read_text().strip())
        date_file.unlink(missing_ok=True)

        lines = read_lines(path)
        start = next(
            (i for i, ln in enumerate(lines) if ln.startswith("Código@")), None
        )
        if start is None:
            return None

        body = [ln for ln in lines[start:] if ln.strip()]
        df = pd.read_csv(
            StringIO("\n".join(body)), sep="@", dtype=str, index_col=False
        )
        df.columns = [slugify(c) for c in df.columns]
        df = df.dropna(subset=["codigo"])

        for col in df.columns:
            if col in TEXT_COLUMNS:
                continue
            df[col] = to_num(df[col], thousands=False)

        df.insert(0, "dt_referencia", pd.Timestamp(dt))
        return df
