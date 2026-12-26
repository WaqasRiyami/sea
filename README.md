# Muscat sea forecast

A free, view-only web page for three fishing areas near Muscat: Al Sifah, Al Fahl and Qurayyat.

**https://waqasriyami.github.io/sea/**

It asks up to six wave models and six wind models for the next 16 days, tests each answer, and shows the average, the lowest and highest, or one model exactly as its owner publishes it. Tap a day for its curve, wind, tide, sun, moon and fishing activity. Nothing about the visitor is stored or sent anywhere.

[How the numbers are made](METHODS.md): the models, the formulas, the checks and their limits.

## How it stays right

| What | How |
| --- | --- |
| Every refresh | Each model is tested on the phone: right place, right time, right units, possible values, new enough. One that fails is left out and the page says why. |
| Every new run | GitHub reads the owners' own files (ECMWF, NOAA, DWD, Météo-France through Copernicus, the UK Met Office, Environment Canada) and the page compares them with its live numbers. |
| Several times a day | A workflow looks for new runs, refreshes a spare copy of all models, and lets a robot open the page like a phone. It is set to start four times an hour, but GitHub often starts it late or skips it. |
| Every third hour | An alarm looks at the public page. When something is still wrong at a second look two minutes later, it opens an issue here. |
| Every week | Each wave model is compared with waves measured by satellites off Muscat. |
| Every change | More than 70,000 checks run first. The page is published only when all of them pass. |

## What is where

| File | What it does |
| --- | --- |
| `index.html`, `style.css`, `app.js` | the screens |
| `engine.js` | gets, tests and averages the models |
| `tide.js` | the tide at the Qurayyat gauge as 24 regular parts, 2026 to 2036 |
| `sw.js` | keeps the page on the phone for days without signal |
| `tools/` | the owners' numbers, the spare copy, the report card, the robot, the build |
| `METHODS.md` | how every number is made |
| `tests/` | the checks, with one frozen moment of real answers |
| `.github/workflows/site.yml` | runs all of it |
| `.github/workflows/watch.yml` | the alarm, through `tools/watch.py` |
| branch `report-card` | the last weekly report card, one file; only the workflow writes it, through `tools/card.py` |

To look at it on a computer: `python tools/build.py`, then open a small web server in `_site`.

## Thanks to

Forecasts: [Open-Meteo](https://open-meteo.com/) (CC BY 4.0) with data from ECMWF (CC BY 4.0), NOAA, DWD, Météo-France, the UK Met Office and Environment and Climate Change Canada. MFWAM and the satellite waves contain Copernicus Marine Service information. Tide gauge: IOC Sea Level Station Monitoring Facility; the tidal parts were found with [UTide](https://github.com/wesleybowman/UTide). Letters: a trimmed and renamed copy of IBM Plex Sans Condensed (SIL Open Font License, see `fonts/LICENSE.txt`).

Forecasts can be wrong. This page does not decide for anyone when to go out.
