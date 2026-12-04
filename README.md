<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/rys-cover.png">
  <img src="docs/media/rys-motion.gif" width="1160" alt="RYS Rental Yield Scanner. A rotating silver dual-fan GPU beside the project wordmark.">
</picture>

# Rental Yield Scanner

See which GPU rentals could pay for themselves, how much a mined coin would cost, and how long a favorable quote stays visible. RYS compares a rental’s estimated output with bids that could buy that quantity. It tracks each offer locally and requires no wallet or API key.

[Run locally](docs/run.md) · [CLI and HTTP API](docs/api.md) · [C libraries](docs/library.md) · [Agent skill](.agents/skills/rental-yield-scanner/SKILL.md) · [Download Docker images](https://github.com/munir-a-khan/rental-yield-scanner/releases/latest)

## Quick start

From a clone of this repository, start the scanner with Docker on Intel, AMD or Apple Silicon.

```sh
docker compose up --build -d
```

The first report appears after the first poll. Compose saves the history between restarts. Stop the service with `docker compose down`. For one scan with Python, run `python3 scan.py once` and open `data/dashboard.html`. [Open the local dashboard](http://127.0.0.1:8787/)

## Use the scanner in another project

| Interface | Start here |
| --- | --- |
| Terminal | `python3 cli.py offers --coin PRL --state positive` lists modeled opportunities. Add `--json` for structured output. |
| Local HTTP | `GET /api/v1/status`, `/api/v1/offers` and `/api/v1/windows` share a versioned schema. [OpenAPI description](openapi.json) |
| Native C | Price a batch in-process with `librysquote`, or read live offers from the local service with `librysclient`. [Build and link](docs/library.md) · [Measured performance](docs/native-performance.md) |
| Agents | Use the repository's `rental-yield-scanner` skill or import the OpenAPI document into a client that can reach your local service. [Skill instructions](.agents/skills/rental-yield-scanner/SKILL.md) |

Without Docker, run `python3 service.py` for the dashboard, API and background polling on loopback. The CLI can also read saved snapshots offline. [CLI examples](docs/api.md) · [Economics](docs/methodology.md)

## Reading the dashboard

![RYS dashboard with synthetic rental comparisons, break-even marks and observed profitable windows](docs/media/dashboard.png)

*The public screenshots and walkthrough use synthetic offers. Your live quotes and history stay on your machine.*

| Question | Where to look |
| --- | --- |
| Does the rental cover its costs? | Compare hourly proceeds after fees with the GPU, disk and estimated transfer costs. An interruptible listing advertises a minimum bid. |
| Does it meet the video's margin? | For Pearl, filter for a spread of at least $0.20 per PRL. For coins with different unit prices, compare net profit as a percentage of rental cost. |
| Would one rental produce enough to sell? | Check the pool payout threshold and exchange order minimum for that session’s expected output. |
| How long did the opportunity last? | Read the first and last consecutive positive observations. One sighting spans zero measured seconds. A quote can disappear between scans. |

[Watch the dashboard walkthrough](docs/media/walkthrough.gif) · [Inspect the default assumptions](settings.json)

## Coverage

Live comparisons cover **Pearl (PRL), Quantus (QTC), Ravencoin (RVN), Ergo (ERG), and Conflux (CFX)**. Each uses its own pool payout, GPU benchmark and spot sell book. [Coin coverage and candidate research](docs/coin-screen.md)

RYS polls verified single-card RTX 4090, 5080 and 5090 offers on Vast.ai, across on-demand and interruptible rentals. GPU benchmarks are matched to the host’s power limit. The defaults model six paid hours at 95% productive time and check fees, order-book depth and data freshness. One GPU can mine one of the alternatives at a time. [Pool and exchange methodology](docs/methodology.md) · [Vast.ai terms](https://vast.ai/terms)

<details>
<summary>Hardware photograph and visual credits</summary>

<img src="docs/media/rtx-4090.jpg" width="440" alt="NVIDIA GeForce RTX 4090 Founders Edition graphics card with its fan and heatsink visible">

RTX 4090 Founders Edition, photographed by **极客湾Geekerwan**. The repository reproduces the Wikimedia Commons crop of a frame from the creator's video under **CC BY 3.0**. [Original video](https://www.youtube.com/watch?v=p8puVPvR4PA) · [Wikimedia file and credits](https://commons.wikimedia.org/wiki/File:Leistungsanalyse_NVIDIA_GeForce_RTX_4090_%28Geekerwan%29_02_cropped.jpg) · [Image license](https://creativecommons.org/licenses/by/3.0/)

The cover uses an original Blender model and the supplied RYS artwork. [Download the vector logo](docs/media/rys-logo.svg) · [View the still cover](docs/media/rys-cover.png)

The dashboard’s labeled filters follow Figma’s Simple Design System. The margin and observation charts are drawn locally from each scan. [Figma design reference](https://www.figma.com/community/file/1380235722331273046/simple-design-system) · [Reference control](https://figma.github.io/sds/storybook/?path=/story/sds-primitives-inputs--story-select-field)

</details>
