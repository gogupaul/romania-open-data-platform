"""Settings and the metric catalogue: one entry here adds a metric to every layer."""

import os
from dataclasses import dataclass, field
from pathlib import Path

GEOS = {"RO": "Romania", "EU27_2020": "EU-27"}


@dataclass(frozen=True)
class Metric:
    id: str
    source: str  # "eurostat" or "worldbank"
    code: str  # dataset (Eurostat) or indicator (World Bank)
    name: str
    domain: str
    unit: str
    bounds: tuple[float, float]  # anything outside is treated as a broken extract
    params: dict = field(default_factory=dict)  # Eurostat dimension filters
    comparable: bool = True  # False for absolute totals, where RO vs EU makes no sense


def _es(id, code, name, domain, unit, bounds, params, comparable=True):
    return Metric(id, "eurostat", code, name, domain, unit, bounds, params, comparable)


def _wb(id, code, name, domain, unit, bounds):
    return Metric(id, "worldbank", code, name, domain, unit, bounds)


METRICS = [
    _es("gdp_per_capita_pps", "nama_10_pc", "GDP per capita (PPS)", "economy", "PPS per inhabitant",
        (0, 200_000), {"unit": "CP_PPS_EU27_2020_HAB", "na_item": "B1GQ"}),
    _es("real_gdp_growth", "nama_10_gdp", "Real GDP growth", "economy", "% y/y",
        (-40, 40), {"unit": "CLV_PCH_PRE", "na_item": "B1GQ"}),
    _es("inflation", "prc_hicp_ainr", "HICP inflation, annual average", "economy", "% y/y",
        (-20, 500), {"unit": "RCH_A_AVG", "coicop18": "TOTAL"}),
    _es("unemployment", "une_rt_a", "Unemployment rate, age 15-74", "economy", "% of labour force",
        (0, 60), {"unit": "PC_ACT", "age": "Y15-74", "sex": "T"}),
    _wb("gdp_per_capita_ppp_wb", "NY.GDP.PCAP.PP.KD", "GDP per capita (PPP, constant 2021 $)", "economy",
        "international $", (0, 200_000)),
    _es("renewables_share", "nrg_ind_ren", "Renewable energy share", "energy", "% of final consumption",
        (0, 100), {"nrg_bal": "REN", "unit": "PC"}),
    _es("energy_import_dependency", "nrg_ind_id", "Energy import dependency", "energy",
        "% of available energy", (-200, 150), {"siec": "TOTAL", "unit": "PC"}),
    _es("electricity_price_household", "nrg_pc_204", "Household electricity price, 2500-4999 kWh", "energy",
        "EUR per kWh, taxes included", (0, 2), {"siec": "E7000", "nrg_cons": "KWH2500-4999", "unit": "KWH", "tax": "I_TAX", "currency": "EUR"}),
    _wb("co2_per_capita", "EN.GHG.CO2.PC.CE.AR5", "CO2 emissions per capita (excl. LULUCF)", "energy",
        "t CO2e per capita", (0, 100)),
    _es("road_deaths", "sdg_11_40", "Road traffic deaths", "transport", "per 100 000 people",
        (0, 100), {"unit": "RT", "tra_infr": "TOTAL"}),
    _es("motorway_length", "road_if_motorwa", "Motorway length", "transport", "km", (0, 200_000),
        {"unit": "KM", "tra_infr": "MWAY"}, comparable=False),
    _es("car_share_passenger", "tran_hv_psmod", "Car share of inland passenger transport", "transport",
        "% of passenger-km", (0, 100), {"vehicle": "CAR"}),
    _es("rail_share_freight", "tran_hv_frmod", "Rail share of freight transport", "transport",
        "% of tonne-km", (0, 100), {"tra_mode": "RAIL", "unit": "PC"}),
]
METRIC_BY_ID = {m.id: m for m in METRICS}


@dataclass(frozen=True)
class Settings:
    home: Path

    @property
    def raw(self) -> Path:
        return self.home / "raw"

    @property
    def curated(self) -> Path:
        return self.home / "curated"

    @property
    def pgdata(self) -> Path:
        return self.home / "pgdata"


def get_settings() -> Settings:
    default = Path(__file__).resolve().parents[2] / "data"
    return Settings(Path(os.environ.get("PLATFORM_HOME", default)))


def report_dir() -> Path:
    default = Path(__file__).resolve().parents[2] / "docs"
    return Path(os.environ.get("PLATFORM_REPORT_DIR", default))
