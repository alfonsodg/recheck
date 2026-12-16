# Recheck

Recheck checks claims with numbers. Send a statistic you read in the news and
Recheck recomputes it on open data (World Bank and Our World in Data) inside an
isolated Luxor Linux VM, then answers with a verdict, the real figure, the
public source and the code it ran. Answers in English or Spanish.

Claims can be a single figure, a change between two years, a comparison
between countries, or a ranking. Paste a paragraph to check every figure in it.

## Worked example

Claim: "Argentina had the highest inflation in the world in 2023"

Answer: MISLEADING. Argentina is #2 of 177 (133.49 %); #1 is Lebanon
(221.34 %). Source:
<https://api.worldbank.org/v2/country/all/indicator/FP.CPI.TOTL.ZG?format=json&date=2023&per_page=400>

More real answers with sources:
<https://github.com/alfonsodg/recheck/blob/develop/docs/EXAMPLES.md>
