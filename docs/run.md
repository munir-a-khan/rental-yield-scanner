# Run the scanner

On Linux, macOS, or WSL, run one scan from the repository root with Python 3.11 or later, then open `data/dashboard.html` in your browser.

```sh
python3 scan.py once
```

For ongoing observations, leave `python3 scan.py watch` running. Stop it with Ctrl-C. Run `python3 scan.py status` to read the saved state. The HTML refreshes every minute. The SQLite history lives in `data/history.sqlite3`. Both files stay on your machine. The scanner uses public endpoints and requires no wallet or credentials. For a local HTTP view, run `python3 service.py` in place of `watch` and open the same localhost address as the Docker service below.

## Docker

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

The standalone container uses the `scanner-data` volume. Stop it with `docker stop rental-yield-scanner`. The build workflow tests each image on its native architecture and checks that both release downloads pass their published checksums. [Build workflow](../.github/workflows/ci.yml)

## Verification

Run the offline tests from the repository root with `python3 -m unittest discover`. They use synthetic inputs.
