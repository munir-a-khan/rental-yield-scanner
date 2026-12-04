# GPU rental scanner

Compare the hourly cost of renting a GPU with the estimated proceeds from mining **Pearl (PRL)** or **Quantus (QTC)**. The scanner reads public rental offers, pool payout estimates, and exchange bid depth. It records how long the same offer remains above break-even across successive scans.

![Scanner dashboard showing synthetic offers, their hourly costs, estimated returns, and observed durations](docs/media/dashboard.png)

*The screenshot and walkthrough use invented prices, identifiers, and results.*

## Run locally

On Linux, macOS, or WSL, run one scan from the repository root with Python 3.11 or later, then open `data/dashboard.html` in your browser.

```sh
python3 scan.py once
```

For ongoing observations, leave `python3 scan.py watch` running. Stop it with Ctrl-C. Run `python3 scan.py status` to read the saved state. The HTML refreshes every minute. The SQLite history lives in `data/history.sqlite3`. Both files stay on your machine. The scanner uses public endpoints and requires no wallet or credentials. For a local HTTP view, run `python3 service.py` in place of `watch` and open the same localhost address as the Docker service below.

### Run with Docker

Build from the repository on a Linux amd64 or arm64 Docker engine, including Docker Desktop on Intel and Apple Silicon Macs.

```sh
docker compose up --build -d
```

Open the [local dashboard](http://127.0.0.1:8787/). The first report appears after a scan finishes. Use `docker compose logs -f scanner` to follow it and `docker compose down` to stop. Compose preserves history in its named `scanner-data` volume. Set `SCANNER_PORT=8888` before the Compose command to use port 8888.

**Use a prebuilt image.** Each main-branch release includes two Docker archives and `SHA256SUMS`. The commands below select your Docker engine’s architecture, resolve the latest release once, verify the matching archive, and load the image. Run them in a download directory. [GitHub Releases](https://github.com/munir-a-khan/rental-yield-scanner/releases)

```sh
set -e
repo=https://github.com/munir-a-khan/rental-yield-scanner
release=$(curl -fsSL -o /dev/null -w '%{url_effective}' "$repo/releases/latest")
tag=${release##*/}
arch=$(docker version --format '{{.Server.Arch}}')
archive="rental-yield-scanner-linux-$arch.tar.gz"
base="$repo/releases/download/$tag"
curl -fL "$base/$archive" -o "$archive"
curl -fL "$base/SHA256SUMS" -o SHA256SUMS
awk -v file="$archive" '$2 == file {print; found=1} END {if (!found) exit 1}' SHA256SUMS > selected.sha256
LC_ALL=C shasum -a 256 -c selected.sha256
docker load --input "$archive"
docker run -d --name rental-yield-scanner --restart unless-stopped --init \
  --read-only --cap-drop ALL --security-opt no-new-privileges:true \
  --tmpfs /tmp:rw,nosuid,nodev,noexec,mode=1777 \
  -v scanner-data:/data -p 127.0.0.1:8787:8787 "rental-yield-scanner:$tag"
```

The standalone container uses the `scanner-data` volume. Stop it with `docker stop rental-yield-scanner`. The build workflow tests each image on its native architecture and checks that both release downloads pass their published checksums. [Build workflow](.github/workflows/ci.yml)

## Read a result

| Dashboard field | Interpretation |
| --- | --- |
| Total cost / h | Provider quote with configured disk, plus estimated transfer charges spread across a rental. An interruptible quote is a bid floor. |
| Revenue / h | Proceeds after fees for this rental’s expected output sold through the current bid book, divided by modeled session hours. |
| Net / h | Estimated revenue minus total cost. Sort by **Closest to break-even** to inspect narrow misses. |
| Cost and net sale price per coin | Total session cost / session coins, compared with sale proceeds after fees / those same coins. |
| Session cash timing | Whether expected output from one rental clears the pool and exchange size thresholds from zero balances. The sources section lists maturity and batch timing. |
| Net / 24 h | Hourly net × 24. This extrapolates the observed margin beyond a shorter session. |
| Positive span | Elapsed time between the first and most recent consecutive positive observations for one offer and coin. One sample spans zero seconds. |
| Unknown | A required market, benchmark, hardware, or freshness check failed. The row gives the reason. |

<details>
<summary>Watch a filter and history walkthrough</summary>

![Synthetic dashboard walkthrough filtering to profitable Pearl offers and then inspecting closed observation windows](docs/media/walkthrough.gif)

</details>

## Coverage and settings

The scanner queries verified, rentable **single-card RTX 4090, 5080 and 5090** listings on Vast.ai. It checks on-demand and interruptible prices separately and matches each offer's reported power limit to a coin-specific profile. A single physical offer can appear once per coin. Summing those scenarios would count the GPU twice. Marketplace grouping and query limits can hide offers.

Edit [settings.json](settings.json) to change the polling interval, productive fraction, selling fee, Quantus miner-fee reserve, transfer volumes, or expected rental duration. Defaults assume a 60-second poll, 95% productive time, a 0.4% selling fee, and a 2.5% Quantus miner-fee reserve. They spread 2 GB downloaded and 0.1 GB uploaded across a six-hour rental. The native watcher reads the settings on each cycle. Rebuild the Docker image to pick up edits to the bundled settings. The [methodology](docs/methodology.md) covers the equations, benchmark sources, pool variance, and how to interpret an interrupted window.

Public feeds include [Vast.ai search](https://docs.vast.ai/api-reference/search/search-offers) · [Peryn pool](https://app.peryn.ai/api/v1/pool) · [Kryptex Quantus pool](https://pool.kryptex.com/qtc) · [Kraken order book](https://docs.kraken.com/api/docs/rest-api/get-order-book/) · [BigONE Quantus order book](https://big.one/api/v3/asset_pairs/QTC-USDT/depth?limit=50). Review the provider's terms before making a separate rental decision. [Vast.ai terms](https://vast.ai/terms)

Run the offline test suite with `python3 -m unittest discover`. It uses synthetic inputs.

## Hardware and credits

<img src="docs/media/rtx-4090.jpg" width="440" alt="NVIDIA GeForce RTX 4090 Founders Edition graphics card with its fan and heatsink visible">

RTX 4090 Founders Edition, photographed by **极客湾Geekerwan**. The repository reproduces the Wikimedia Commons crop of a frame from the creator's video under **CC BY 3.0**. [Original video](https://www.youtube.com/watch?v=p8puVPvR4PA) · [Wikimedia file and credits](https://commons.wikimedia.org/wiki/File:Leistungsanalyse_NVIDIA_GeForce_RTX_4090_%28Geekerwan%29_02_cropped.jpg) · [Image license](https://creativecommons.org/licenses/by/3.0/)

Leveraged Gnome's rental-cost calculation inspired the comparison. His companion material explains accepted work, fees, and retrospective accounting. This scanner independently implements public quote collection and candidate-window tracking. [Original video](https://www.youtube.com/watch?v=bycNMRw5LLs&t=139s) · [Creator's economics notes at a pinned revision](https://github.com/Gnome101/pearl-cloud-mining-skill/blob/ff9b4c8311d9d4e223fbec569dc747f17a50e536/skills/pearl-cloud-mining/references/economics-and-auditing.md)

MultiPoolMiner and RainbowMiner benchmark rigs and switch among mining pools or algorithms. This independently written scanner evaluates prospective rental offers and records their observed profitable intervals before any hardware is leased. [MultiPoolMiner source](https://github.com/MultiPoolMiner/MultiPoolMiner/tree/d009ddea0b0a815f5a2fbc3aaf1266cb1bd5fb23) · [RainbowMiner source](https://github.com/RainbowMiner/RainbowMiner/tree/174f6cc6d51d2a49e575bb26da6bdb1f81f2c2e2)
