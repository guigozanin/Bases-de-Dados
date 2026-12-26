"""
ANBIMA Scraper - Web scraper para captura de dados financeiros da ANBIMA.

Este pacote fornece ferramentas para capturar dados financeiros do site da ANBIMA,
incluindo índices, indicadores, curvas de juros e outros dados de mercado.
"""

__version__ = "2.0.0"
__author__ = "Original Author"
__email__ = "royopa@gmail.com"

from .core.anbima_scraper import ANBIMAScraper
from .scrapers.idka import IDKAScraper
from .scrapers.indicators import IndicatorsScraper
from .scrapers.ima import IMAScraper
from .scrapers.curves import CurvesScraper
from .scrapers.debentures import DebenturesScraper

__all__ = [
    "ANBIMAScraper",
    "IDKAScraper", 
    "IndicatorsScraper",
    "IMAScraper",
    "CurvesScraper",
    "DebenturesScraper",
] 

from anbima_scraper import ANBIMAScraper

scraper = ANBIMAScraper()

# https://github.com/royopa/anbima_scraper/blob/master/README.md




#!/usr/bin/env python3
"""
Exemplo completo de uso do ANBIMA Scraper.
"""

from anbima_scraper import ANBIMAScraper

def main():
    # Criar instância
    scraper = ANBIMAScraper()
    
    # Verificar status atual
    print("Status atual:")
    status = scraper.get_scraper_status()
    for name, last_date in status.items():
        date_str = last_date.strftime("%Y-%m-%d") if last_date else "Sem dados"
        print(f"  {name}: {date_str}")
    
    # Executar scrapers
    print("\nExecutando scrapers...")
    results = scraper.run_all()
    
    # Mostrar resultados
    print("\nResultados:")
    for name, success in results.items():
        status = "✓" if success else "✗"
        print(f"{status} {name}")

if __name__ == "__main__":
    main()