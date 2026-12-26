# ECMWF wave charts for the reader test

Source: ECMWF open charts, Wave ENSgram (`classical_wave`), https://charts.ecmwf.int — © ECMWF, CC BY 4.0; each PDF prints "Created at" when ECMWF drew it.

| File | What it is |
| --- | --- |
| `ecmwf_chart_12Z_sifah.pdf` | chart for 23.44°N 58.86°E (Sifah), run of 22 December 2026 12 UTC |
| `ecmwf_chart_12Z_fahl.pdf` | chart for 23.66°N 58.48°E (Fahl), same run |
| `ecmwf_chart_12Z_qurayyat.pdf` | chart for 23.30°N 58.93°E (Qurayyat), same run |
| `ec9_12z.json` | the 9 km model's numbers for those three charts, per area: rows of `[unix time, wave height read from the chart (m), wave height from the service (m), wave period read from the chart (s), wave period from the service (s)]`, 40 rows every 6 hours from 18 UTC on 22 December to 12 UTC on 1 January |
| `ecmwf_chart_00Z_sifah.pdf` | chart for 23.44°N 58.86°E (Sifah), run of 25 December 2026 00 UTC, fetched with `base_time=2026-12-25T00:00:00Z` |
| `ecmwf_chart_00Z_sifah.json` | what the reader before the noon fix gives for that midnight chart: `run`, and `out` with `Speed`, `height` and `Period`, each a time in unix seconds to its value |
