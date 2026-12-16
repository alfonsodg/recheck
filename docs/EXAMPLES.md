<!-- markdownlint-disable MD013 -->

# Worked examples

Real answers produced by the live agent on 2026-12-16 (ai1-aws, develop
`aaddbfe`), copied verbatim. Anyone can open each source link to check the figure,
and the code that produced every verdict is
[`src/recheck/verdict.py`](../src/recheck/verdict.py) with
[`src/recheck/sources.py`](../src/recheck/sources.py).

The Luxor workspace had no purchased credits that day, so each VM ran offline on
data prefetched by the agent; the proof line says so.

## Inflation in Peru was above 8% in 2022

```text
✅ **TRUE**

Claim: Inflation, consumer prices in PER, 2022, above 8.00 %. World Bank value for 2022: **8.33 %**.

`2013 ▂▃▃▃▃▁▂▂▄█ 2022`

Source: https://api.worldbank.org/v2/country/PER/indicator/FP.CPI.TOTL.ZG?format=json&date=2022

`Nebius Token Factory | deepseek-ai/DeepSeek-V4.1-Flash-1017 | 1489 ms | 63.1 tok/s`

`Luxor sandbox 01a27ec2-da75-7172-95ed-5a4e0ab00f94 | exit 0 | 962 ms | offline: data prefetched by the agent`

Code run in the sandbox: https://github.com/alfonsodg/recheck/blob/develop/src/recheck/verdict.py

`Recheck | status: completed | model: deepseek-ai/DeepSeek-V4.1-Flash-1017 | latency: 2865 ms`
```

## The world population passed 8 billion in 2022

```text
⚠️ **MISLEADING**

Claim: Population in the world, 2022, at least 8.00 billion people. World Bank value for 2022: **7.99 billion people**.

`2013 ▁▂▃▄▄▅▆▇▇█ 2022`

Source: https://api.worldbank.org/v2/country/WLD/indicator/SP.POP.TOTL?format=json&date=2022

`Nebius Token Factory | deepseek-ai/DeepSeek-V4.1-Flash-1017 | 1837 ms | 88.7 tok/s`

`Luxor sandbox 01a27ec2-eaf9-753a-8941-8cc83464a371 | exit 0 | 1027 ms | offline: data prefetched by the agent`

Code run in the sandbox: https://github.com/alfonsodg/recheck/blob/develop/src/recheck/verdict.py

`Recheck | status: completed | model: deepseek-ai/DeepSeek-V4.1-Flash-1017 | latency: 3181 ms`
```

## Argentina had the highest inflation in the world in 2023

```text
⚠️ **MISLEADING**

Inflation, consumer prices, 2023, highest: ARG is **#2 of 177** (133.49 %); #1 is LBN (221.34 %). Claim: #1.

Source: https://api.worldbank.org/v2/country/all/indicator/FP.CPI.TOTL.ZG?format=json&date=2023&per_page=400

`Nebius Token Factory | deepseek-ai/DeepSeek-V4.1-Flash-1017 | 2280 ms | 57.9 tok/s`

`Luxor sandbox 01a27ec2-fda1-78e0-985e-87227a73448c | exit 0 | 1231 ms | offline: data prefetched by the agent`

Code run in the sandbox: https://github.com/alfonsodg/recheck/blob/develop/src/recheck/verdict.py

`Recheck | status: completed | model: deepseek-ai/DeepSeek-V4.1-Flash-1017 | latency: 3858 ms`
```

## US GDP more than doubled between 2000 and 2023

```text
✅ **TRUE**

GDP in USA: 10.25 trillion current US$ in 2000 → 27.81 trillion current US$ in 2023. Change: **×2.71** (claim: above ×2).

`2000 ▁▁▁▁▂▂▂▃▃▃▃▃▃▄▄▄▄▅▅▆▅▆▇█ 2023`

Source: https://api.worldbank.org/v2/country/USA/indicator/NY.GDP.MKTP.CD?format=json&date=2000:2023

`Nebius Token Factory | deepseek-ai/DeepSeek-V4.1-Flash-1017 | 1659 ms | 76.6 tok/s`

`Luxor sandbox 01a27ec3-0e35-7bfe-8aaf-385bd2e940f2 | exit 0 | 947 ms | offline: data prefetched by the agent`

Code run in the sandbox: https://github.com/alfonsodg/recheck/blob/develop/src/recheck/verdict.py

`Recheck | status: completed | model: deepseek-ai/DeepSeek-V4.1-Flash-1017 | latency: 2827 ms`
```

## China emitted more CO2 than any other country in 2022

```text
✅ **TRUE**

Annual CO2 emissions, 2022, highest: CHN is **#1 of 220** (11.70 billion t); #1 is CHN (11.70 billion t). Claim: #1.

Source: https://ourworldindata.org/grapher/annual-co2-emissions-per-country?tab=table&time=2022

`Nebius Token Factory | deepseek-ai/DeepSeek-V4.1-Flash-1017 | 1504 ms | 74.5 tok/s`

`Luxor sandbox 01a27ec3-1cf2-7ab0-8e17-ec4f42d05bf0 | exit 0 | 2170 ms | offline: data prefetched by the agent`

Code run in the sandbox: https://github.com/alfonsodg/recheck/blob/develop/src/recheck/verdict.py

`Recheck | status: completed | model: deepseek-ai/DeepSeek-V4.1-Flash-1017 | latency: 3899 ms`
```

## La inflación de Argentina fue menor al 100% en 2023

```text
❌ **FALSO**

Afirmación: Inflación, precios al consumidor en ARG, 2023, menos de 100.00 %. Valor del Banco Mundial para 2023: **133.49 %**.

`2018 ▁▂▂▂▄█ 2023`

Fuente: https://api.worldbank.org/v2/country/ARG/indicator/FP.CPI.TOTL.ZG?format=json&date=2023

`Nebius Token Factory | deepseek-ai/DeepSeek-V4.1-Flash-1017 | 1448 ms | 76.7 tok/s`

`Luxor sandbox 01a27ec3-301b-7da1-9851-14f8e4e65e2d | exit 0 | 878 ms | offline: data prefetched by the agent`

Código ejecutado en el sandbox: https://github.com/alfonsodg/recheck/blob/develop/src/recheck/verdict.py

`Recheck | status: completed | model: deepseek-ai/DeepSeek-V4.1-Flash-1017 | latency: 2646 ms`
```
