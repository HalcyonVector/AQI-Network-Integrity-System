"""The page's logo, icon and footer."""

from __future__ import annotations

import html

from dashboard_config import GITHUB_URL, REPO_URL

# Logo: a monitoring ring, a drifting air-quality wave, and three linked station nodes. Inline so the
# page stays a single file; the favicon is the same mark (xmlns is percent-encoded to keep the page
# free of any http:// address).
LOGO_SVG = (
    '<svg class="logo" viewBox="0 0 48 48" role="img" aria-label="AQI NIS logo">'
    '<defs><linearGradient id="lg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#a3d2b8"/><stop offset="1" stop-color="#5fb3d6"/></linearGradient></defs>'
    '<rect x="2" y="2" width="44" height="44" rx="13" fill="rgba(111,191,178,.10)" stroke="url(#lg)" stroke-width="1.6"/>'
    '<path d="M8 29 C13 21 17 21 22 28 S31 35 40 22" fill="none" stroke="url(#lg)" stroke-width="2.4" stroke-linecap="round"/>'
    '<path d="M14 15 L24 11 L34 16" fill="none" stroke="#a3d2b8" stroke-opacity=".55" stroke-width="1.3"/>'
    '<circle cx="14" cy="15" r="2.6" fill="#a3d2b8"/><circle cx="24" cy="11" r="2.6" fill="#dfb277"/><circle cx="34" cy="16" r="2.6" fill="#a3d2b8"/></svg>'
)
FAVICON = (
    "data:image/svg+xml,%3Csvg xmlns='http%3A//www.w3.org/2000/svg' viewBox='0 0 48 48'%3E"
    "%3Crect x='2' y='2' width='44' height='44' rx='13' fill='%230c171b' stroke='%236fbfb2' stroke-width='2'/%3E"
    "%3Cpath d='M8 29 C13 21 17 21 22 28 S31 35 40 22' fill='none' stroke='%23a3d2b8' stroke-width='3' stroke-linecap='round'/%3E"
    "%3Ccircle cx='14' cy='15' r='3' fill='%23a3d2b8'/%3E%3Ccircle cx='24' cy='11' r='3' fill='%23dfb277'/%3E%3Ccircle cx='34' cy='16' r='3' fill='%23a3d2b8'/%3E%3C/svg%3E"
)
LICENSE_URL = REPO_URL + "/blob/master/LICENSE"
# Footer content. Every URL was checked to resolve; with the project links they are the only external
# addresses the page carries.
# (name, url, what it provides)
FOOTER_DATA = [
    (
        "CPCB real-time AQI via data.gov.in",
        "https://www.data.gov.in/catalog/real-time-air-quality-index-various-locations",
        "Hourly AQI sub-indices for every station in India (the live feed), plus the NCR-only file.",
    ),
    (
        "CPCB yearly station files (Vonter/india-cpcb-aqi, ODbL)",
        "https://github.com/Vonter/india-cpcb-aqi",
        "15-minute station records for 2015 to 2025, republished from CPCB&rsquo;s data repository.",
    ),
    ("OpenAQ", "https://docs.openaq.org", "Hourly PM2.5 concentrations from the same stations, in &micro;g/m&sup3;."),
    (
        "NASA FIRMS",
        "https://firms.modaps.eosdis.nasa.gov",
        "Satellite active-fire detections and their radiative power, live and the 2015 to 2025 archive.",
    ),
    (
        "MODIS MAIAC AOD, Earth Engine",
        "https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MCD19A2_GRANULES",
        "Aerosol optical depth, sampled at each station.",
    ),
    (
        "ERA5, Copernicus CDS",
        "https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels",
        "Wind, boundary-layer height, temperature and rain.",
    ),
]
# (citation, url)
FOOTER_REFS = [
    ("Benjamini and Hochberg (1995), controlling the false discovery rate", "https://www.jstor.org/stable/2346101"),
    ("Lyapustin et al. (2018), MAIAC aerosol retrieval for MODIS", "https://doi.org/10.5194/amt-11-5741-2018"),
    ("Giglio et al. (2016), MODIS Collection 6 active fire detection", "https://doi.org/10.1016/j.rse.2016.02.054"),
    (
        "Hersbach et al. (2020), the ERA5 reanalysis (dataset page)",
        "https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels",
    ),
    ("Air quality index categories (India section)", "https://en.wikipedia.org/wiki/Air_quality_index#India"),
]
FOOTER_URLS = [GITHUB_URL, REPO_URL, LICENSE_URL] + [u for _, u, _ in FOOTER_DATA] + [u for _, u in FOOTER_REFS]


def _a(url: str, text: str) -> str:
    return f'<a href="{url}" target="_blank" rel="noopener">{text}</a>'


def footer_html() -> str:
    data = "".join(f"<li>{_a(u, html.escape(n))}<span>{d}</span></li>" for n, u, d in FOOTER_DATA)
    refs = "".join(f"<li>{_a(u, html.escape(n))}</li>" for n, u in FOOTER_REFS)
    return (
        '<footer class="foot"><div class="foot-grid">'
        "<div><h3>About</h3><p>Checks whether India&rsquo;s air-quality monitoring network can be trusted: data health, station drift and neighbour checks nationally, "
        "with Delhi NCR as a deeper case that adds gap filling, weather, satellite and fire evidence. It is exploratory analysis,  not an official AQI or a health advisory. "
        f"{_a(REPO_URL, 'Source code')}.</p></div>"
        f"<div><h3>Data</h3><ul>{data}</ul></div>"
        f"<div><h3>References</h3><ul>{refs}</ul></div></div>"
        '<div class="foot-bar"><span>Built by <b>Sagnik</b></span>'
        f"{_a(GITHUB_URL, 'GitHub @HalcyonVector')}{_a(REPO_URL, 'Repository')}{_a(LICENSE_URL, 'License')}</div></footer>"
    )
