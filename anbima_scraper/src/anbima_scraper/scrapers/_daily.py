"""Base class and helpers for scrapers that download one file per day."""

import logging
import re
import unicodedata
from abc import abstractmethod
from datetime import date
from pathlib import Path
from typing import List, Optional

import pandas as pd

from ..config.settings import RAW_DATA_DIR
from ..core.scraper import BaseScraper

logger = logging.getLogger(__name__)


def slugify(text: str) -> str:
    """Convert a column header to snake_case ascii (e.g. 'Variação (%)')."""
    t = re.sub(r"<[^>]*>", "", str(text))
    t = t.replace("%", " perc ")
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    return re.sub(r"[^0-9a-zA-Z]+", "_", t).strip("_").lower()


def to_num(series: pd.Series, thousands: bool = True) -> pd.Series:
    """Convert Brazilian formatted numbers ('1.234,56', '13,56%') to float."""
    s = series.astype(str).str.strip().str.replace("%", "", regex=False)
    if thousands:
        s = s.str.replace(".", "", regex=False)
    s = s.str.replace(",", ".", regex=False)
    return pd.to_numeric(s, errors="coerce")


def read_lines(path: Path) -> List[str]:
    """Read an ANBIMA file (latin1) as a list of lines."""
    with open(path, "r", encoding="latin1") as f:
        return f.read().splitlines()


class DailyFileScraper(BaseScraper):
    """Download one file per business day, parse it and append to the base."""

    def __init__(self, name: str):
        super().__init__(name)
        self.download_dir = RAW_DATA_DIR / name
        self.download_dir.mkdir(parents=True, exist_ok=True)

    @abstractmethod
    def _download(self, dt: date) -> List[Path]:
        """Download the file(s) of a date. Return the paths downloaded."""

    @abstractmethod
    def _parse(self, path: Path) -> Optional[pd.DataFrame]:
        """Parse a downloaded file. Must return a 'dt_referencia' column."""

    def scrape(self, start_date: Optional[date] = None,
               end_date: Optional[date] = None) -> bool:
        try:
            if start_date is None or end_date is None:
                dates = self.get_download_dates()
            else:
                dates = self.calendar.get_business_days_range(
                    start_date, end_date
                )

            files: List[Path] = []
            for dt in dates:
                if not self.calendar.is_business_day(dt):
                    continue
                files.extend(self._download(dt))

            if not files:
                logger.info(f"{self.name}: no files downloaded")
                return True

            frames = []
            for path in files:
                df = self._parse(path)
                if df is not None and not df.empty:
                    frames.append(df)
                else:
                    logger.warning(f"{self.name}: no valid data in {path.name}")
                path.unlink(missing_ok=True)

            if not frames:
                logger.warning(f"{self.name}: no valid data found")
                return True

            combined = pd.concat(frames, ignore_index=True)

            last_date = self.get_last_available_date()
            if last_date is not None:
                dts = pd.to_datetime(combined["dt_referencia"]).dt.date
                combined = combined[dts > last_date]

            if combined.empty:
                logger.info(f"{self.name}: no new data to add")
                return True

            ok = self.append_data(combined)
            if ok:
                logger.info(f"{self.name}: added {len(combined)} records")
            return ok

        except Exception as e:
            logger.error(f"Error scraping {self.name}: {e}")
            return False
