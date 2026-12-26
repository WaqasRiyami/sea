# How the numbers are made

This page explains every number on the site: where it comes from, how it is worked out, when it is left out and how far to trust it. The formulas are in `engine.js` and `tide.js`; if this page and the code ever disagree, the code is what runs.

All times are Muscat time (UTC+4). A forecast can be wrong even when every check here passes.

## 1. The models

Forecasts come from the agencies below through [Open-Meteo](https://open-meteo.com/), one request for each model.

| Model | Agency | Used for | Looks ahead | Too old after |
| --- | --- | --- | --- | --- |
| ECMWF 9 km | ECMWF | waves | 360 h | 34 h |
| ECMWF 25 km | ECMWF | waves | 360 h | 34 h |
| GFS Wave 16 km | NOAA | waves, swell | 384 h | 26 h |
| GFS Wave 25 km | NOAA | waves, swell | 384 h | 26 h |
| GWAM 25 km | DWD | waves, swell | 174 h | 31 h |
| MFWAM 8 km | Météo-France, Copernicus Marine | waves, swell | 240 h | 39 h |
| ECMWF | ECMWF | wind and weather | 360 h | 34 h |
| GFS | NOAA | wind and weather | 384 h | 26 h |
| ICON | DWD | wind and weather | 180 h | 31 h |
| ARPEGE | Météo-France | wind and weather | 102 h | 31 h |
| UK Met Office | UK Met Office | wind and weather | 168 h | 34 h |
| GEM Canada | Environment and Climate Change Canada | wind and weather | 240 h | 33 h |

The age of a model is counted from the start of its run, not from when the page was opened.

## 2. The places

Each model works in squares. For each area the page uses the closest square where that model really has sea, up to 11 km away. The points were chosen one by one and are listed at the top of `engine.js`. A square on land gives too little wind, and some models have no sea there at all.

GFS Wave 25 km has no sea point near Qurayyat, so five wave models count there and six in the other two areas. At Al Sifah both GFS wave models read the same NOAA point, so they are equal there.

GFS gusts come from a coarser NOAA file. At Al Sifah that point is 20 km out, so a GFS gust can be lower than its wind.

## 3. When a model is left out

Every answer is tested on the phone before it may count. A model is left out, and the page says why, when its answer:

- is for a place more than 30 km from the one asked for;
- is in the wrong time zone, the wrong units or the wrong order, or is not complete;
- has more than 2% impossible values, or gaps in more than 10% of its hours;
- shows the same values for 24 hours in a row;
- has no data, or for wind only zeros;
- is older than the limit in the table above, or more than 12 hours behind the other models.

Possible values are: wave height 0.01 to 20 m, period 0.5 to 30 s, wind 0 to 250 km/h, gusts 0 to 350 km/h, pressure 900 to 1080 hPa.

When every wave model or every wind model is too old, the old numbers are shown with a warning.

When the service does not answer, the page uses the copy saved on the phone or this site's own spare copy, whichever is newer, and says so.

## 4. The numbers

**Average.** The plain average of all models that have a value at that hour. No model counts more than another. ECMWF and GFS each have two wave models, so each of them counts twice. The small number says how many models were used; it gets smaller towards the last days because some models stop earlier.

**Low to high.** The lowest and the highest model at that hour.

**One model.** Height, period, direction and main swell exactly as the agency publishes them.

**Wave height.** The average of the highest third of the waves, wind waves and swell together. One wave can be about twice as high.

**Swell height.** In Average and Low to high, all swells of a model are put together: the square root of the sum of their squared heights. ECMWF gives no swell here, so at most four models count.

**Swell period.** The periods of a model's swells, averaged by the square of their heights, so the bigger swell counts more.

**GFS periods.** GFS publishes peak periods, the other models average periods. Peak periods are longer, so GFS periods are multiplied by 0.9 before they are averaged with the others. For the wave period and the power, all of its separate waves are weighed together first.

**GFS 25 km at Al Sifah.** The service fills the hours where NOAA reports no such wave. The page takes the separate waves from the 16 km version instead, which reads the same NOAA point and keeps the blanks.

**Power.** 0.49 × height² × average period, in kW for each metre. This is the usual formula for deep water. No agency in this feed publishes power, so it is an estimate. Sites that use the peak period show higher figures.

**Wind and gusts.** Wind is the average speed 10 metres above the sea. Gusts are the short, stronger blows.

**Rain.** The next three hours added up.

**Directions.** Averaged as arrows, so north-west and north-east give north. Letters say where the wind or sea comes from; arrows point where it is heading. When the models point too many different ways the page says "mixed".

**≈** The agency gives a value only every 6 hours that far ahead (ECMWF and the UK Met Office after 144 hours). The service fills in the hours between.

**Pink corner.** The lowest and the highest model are at least this far apart:

| Height | Swell | Period | Power | Wind | Gusts |
| --- | --- | --- | --- | --- | --- |
| 0.5 m | 0.5 m | 3 s | 3 kW | 12 km/h | 20 km/h |

## 5. The mark at the top

A robot on GitHub reads the agencies' own files for the newest run. The page compares them with the numbers it is about to show.

| Mark | Meaning |
| --- | --- |
| Tick | Every model is there, and each equals its agency's own file |
| Dash | Some models are not compared yet, often because their forecast is new; or the page is still loading |
| ! | At least one model differs from its agency's file, or is left out |

A model counts as equal when at least 8 numbers were compared and none is further off than rounding explains:

| Height, swell | Period | Wave direction | Wind | Wind direction |
| --- | --- | --- | --- | --- |
| 0.015 m | 0.06 s | 1.5° | 0.6 km/h | 3° |

The direction of waves lower than 0.1 m and of wind below 6 km/h is not compared. For 40 minutes after a new run a difference counts as "not compared yet", because the service may still be handing out the run before.

Three limits of this check:

- It compares a sample of hours, not each number on the page. Gusts, rain, pressure and visibility are not compared.
- ECMWF does not publish every value of its 9 km wave model at these points. At the 00 and 12 UTC runs the page is compared with ECMWF's own chart. Otherwise ECMWF's public 0.1° file is worked out again from the 9 km values around Muscat, and the two must match.
- **A tick means that the numbers are the agency's own. It does not mean that the forecast will come true.**

## 6. The report card

Once a week the waves of each model are compared with waves measured by satellites (Copernicus Marine Service) in the open sea off Muscat over the last 90 days. The page shows how far each model was off on average.

It is a test in the open sea of the model's newest numbers for each day. It is not a test of a forecast several days ahead, and not of the sea close to the coast.

## 7. The tide

The tide is worked out in the page, so it needs no signal. It is the sum of 24 regular parts, each with its own size, speed and timing. They were fitted to readings of the Qurayyat gauge from February to December 2026 (IOC Sea Level Station Monitoring Facility) with [UTide](https://github.com/wesleybowman/UTide). `tide.js` holds the parts for 2026 to 2036.

Against the gauge in December, half the times were within 10 minutes and nine in ten within 20.

| Area | Turns after Qurayyat | Size against Qurayyat |
| --- | --- | --- |
| Qurayyat | – | 1 |
| Al Sifah | 4 min | 1.03 |
| Al Fahl | 9 min | 1.06 |

The values for Al Sifah and Al Fahl are estimates. Nobody has measured the tide there for this page.

Heights are above or below the average sea level, not above the depth shown on a sea chart. Wind and air pressure can move the water, and that is not included.

## 8. Fishing activity

Each group of fish gets a rating from 0 to 1. Half of it is the wind, half the moon.

- **Wind:** the average of 04:00, 07:00, 10:00 and 13:00. At 6 km/h or less it gives the full half, at 22 km/h or more nothing, and evenly in between.
- **Moon for tuna and mahi:** best between new moon and first half moon.
- **Moon for kingfish:** the darker the better.
- **Moon for hammour:** best at the half moons.
- **All fish:** the average of the groups that are open.

High and Low are the best and the worst 30% of days in a full year of Al Sifah sea wind and moon. Kingfish shows "Closed" from 15 August to 15 October. That date is written in the code and has to be changed by hand if the law changes.

The studies behind the moon rules are linked in the page under "What the numbers mean". They come from other seas, and the moon effects are small. **The rating has never been checked against catches in Oman.**

## 9. What this page cannot tell

- How the sea is this minute. There is no buoy or camera behind it.
- What happens close to rocks, in the marina or in a sudden squall. The squares of the models are 8 to 25 km wide for waves.
- Whether it is safe to go out. The official warnings and your own eyes come first.
