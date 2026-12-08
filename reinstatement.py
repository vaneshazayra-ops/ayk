"""Automation POST reinstatement/process dengan sales number acak.

Didesain untuk dijalankan headless (lokal maupun Devin Cloud):
  - progres disimpan di state.json, run bisa dilanjutkan tanpa duplikat
  - ringkasan mesin-terbaca di summary.json
  - batas waktu per-run lewat --max-runtime

Contoh:
    python reinstatement.py --count 50
    python reinstatement.py --count 50 --prefix SAKELK --digits 12
    python reinstatement.py --count 3 --sales SAKELK019670756051 SAKELK019670756053
    python reinstatement.py --count 20 --list-file candidates.txt
    python reinstatement.py --count 500 --max-runtime 600 --quiet

Token & konfigurasi lewat env: LOOP_TOKEN, LOOP_DATA_GROUP, LOOP_SLEEP.
LOOP_TOKEN dibaca dari env atau file .env (tidak di-commit).

Exit code: 0 selesai, 2 token ditolak, 4 berhenti karena --max-runtime (bisa dilanjutkan).
"""

import argparse
import csv
import json
import os
import random
import sys
import time
from datetime import datetime

import requests

def muat_dotenv(path=".env"):
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for baris in f:
            baris = baris.strip()
            if not baris or baris.startswith("#") or "=" not in baris:
                continue
            kunci, nilai = baris.split("=", 1)
            os.environ.setdefault(kunci.strip(), nilai.strip().strip("'\""))


muat_dotenv()

URL = "https://loop-lite.esb.co.id/api/web/app/reinstatement/process"
DATA_GROUP = os.getenv("LOOP_DATA_GROUP", "AYAMKEPRABON")
SLEEP_SECONDS = float(os.getenv("LOOP_SLEEP", "5"))
TIMEOUT = 30
LOG_FILE = "hasil.csv"
STATE_FILE = "state.json"
SUMMARY_FILE = "summary.json"

HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/plain, */*",
    "DataGroup-Code": DATA_GROUP,
    "Sec-Fetch-Site": "cross-site",
    "Sec-Fetch-Mode": "cors",
    "Origin": "https://lite.esbloop.co.id",
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.3 "
        "Mobile/15E148 Safari/604.1"
    ),
    "Referer": "https://lite.esbloop.co.id/",
    "Sec-Fetch-Dest": "empty",
    "Accept-Language": "en-GB,en-US;q=0.9,en;q=0.8",
    "Priority": "u=3, i",
}

KATEGORI = [
    ("CLAIMED", ("already claimed", "sudah diklaim", "already been claimed")),
    ("INVALID", ("not eligible", "tidak memenuhi", "ineligible", "not valid")),
    ("EXPIRED", ("more than 7 days", "cannot be reinstated", "expired", "kedaluwarsa")),
    ("SUCCESS", ("success", "berhasil", "reinstated", "reinstatement process")),
]


def ambil_pesan(resp):
    try:
        data = resp.json()
    except ValueError:
        return resp.text.strip()[:300]

    if isinstance(data, dict):
        for key in ("message", "msg", "error", "description", "status"):
            nilai = data.get(key)
            if isinstance(nilai, str) and nilai.strip():
                return nilai.strip()
        for wadah in ("data", "result", "errors"):
            isi = data.get(wadah)
            if isinstance(isi, dict):
                for key in ("message", "msg", "error"):
                    nilai = isi.get(key)
                    if isinstance(nilai, str) and nilai.strip():
                        return nilai.strip()
            elif isinstance(isi, str) and isi.strip():
                return isi.strip()
    return json.dumps(data, ensure_ascii=False)[:300]


def klasifikasi(pesan, status_code):
    teks = pesan.lower()
    for nama, kata_kunci in KATEGORI:
        if any(k in teks for k in kata_kunci):
            return nama
    if status_code >= 400:
        return f"HTTP_{status_code}"
    return "LAINNYA"


def buat_sales_no(rng, prefix, digits):
    return f"{prefix}{rng.randint(0, 10 ** digits - 1):0{digits}d}"


def mutasi_sales_no(rng, base, jumlah_mutasi):
    posisi_digit = [i for i, c in enumerate(base) if c.isdigit()]
    pilih = rng.sample(posisi_digit, min(jumlah_mutasi, len(posisi_digit)))
    karakter = list(base)
    for i in pilih:
        karakter[i] = str(rng.randint(0, 9))
    return "".join(karakter)


def daftar_kandidat(args):
    if args.sales:
        return list(args.sales)
    if args.list_file:
        with open(args.list_file, encoding="utf-8") as f:
            return [b.strip() for b in f if b.strip() and not b.startswith("#")]
    return None


def aliran_kandidat(args, rng):
    tetap = daftar_kandidat(args)
    if tetap is not None:
        if not tetap:
            raise SystemExit("Daftar sales number kosong.")
        i = 0
        while True:
            yield tetap[i % len(tetap)]
            i += 1

    terpakai = set()
    while True:
        if args.base:
            nomor = mutasi_sales_no(rng, args.base, args.mutate)
            if nomor == args.base:
                continue
        else:
            nomor = buat_sales_no(rng, args.prefix, args.digits)
        if nomor in terpakai:
            continue
        terpakai.add(nomor)
        yield nomor


def muat_state(path, seed, reset):
    if reset or not os.path.exists(path):
        return {"seed": seed, "attempted": 0, "stats": {}, "found": [], "riwayat": []}
    with open(path, encoding="utf-8") as f:
        state = json.load(f)
    state.setdefault("stats", {})
    state.setdefault("found", [])
    state.setdefault("riwayat", [])
    if state.get("seed") is None:
        state["seed"] = seed
    return state


def simpan_json(path, data):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def tulis_summary(path, state, args, status, alasan):
    simpan_json(path, {
        "target": args.count,
        "attempted": state["attempted"],
        "status": status,
        "stopped_reason": alasan,
        "seed": state["seed"],
        "stats": state["stats"],
        "found": state["found"],
        "log": args.log,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    })


def main():
    parser = argparse.ArgumentParser(description="POST reinstatement dengan sales number acak")
    parser.add_argument("--count", "-n", type=int, default=10, help="total percobaan yang ingin dicapai (kumulatif)")
    parser.add_argument("--prefix", default="SAKELK", help="prefix sales number (default SAKELK)")
    parser.add_argument("--digits", type=int, default=12, help="jumlah digit acak (default 12)")
    parser.add_argument("--base", help="sales number contoh; digit-nya diacak, prefix tetap")
    parser.add_argument("--mutate", type=int, default=1, help="jumlah digit yang diubah saat pakai --base (default 1)")
    parser.add_argument("--sales", nargs="+", help="pakai sales number tertentu, bukan acak")
    parser.add_argument("--list-file", help="file berisi daftar sales number, satu per baris")
    parser.add_argument("--sleep", type=float, default=SLEEP_SECONDS, help="jeda antar POST (default 5 detik)")
    parser.add_argument("--log", default=LOG_FILE, help=f"file CSV hasil (default {LOG_FILE})")
    parser.add_argument("--state", default=STATE_FILE, help=f"file progres (default {STATE_FILE})")
    parser.add_argument("--summary", default=SUMMARY_FILE, help=f"ringkasan JSON (default {SUMMARY_FILE})")
    parser.add_argument("--seed", type=int, default=None, help="seed acak agar urutan bisa diulang")
    parser.add_argument("--reset", action="store_true", help="hapus progres lama dan mulai dari awal")
    parser.add_argument("--max-runtime", type=float, default=0, help="berhenti setelah N detik (0 = tanpa batas)")
    parser.add_argument("--quiet", action="store_true", help="hanya cetak ringkasan akhir")
    args = parser.parse_args()

    if args.count <= 0:
        parser.error("--count harus lebih dari 0")

    seed = args.seed if args.seed is not None else random.randrange(1, 10 ** 9)
    state = muat_state(args.state, seed, args.reset)
    if args.seed is not None:
        state["seed"] = args.seed

    token = os.getenv("LOOP_TOKEN", "").strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    if not token:
        print("LOOP_TOKEN belum diisi. Isi di file .env atau env var, lalu jalankan ulang.", file=sys.stderr)
        return 1

    session = requests.Session()
    session.headers.update(HEADERS)
    session.headers["Authorization"] = f"Bearer {token}"

    baris_baru = not os.path.exists(args.log)
    log = open(args.log, "a", newline="", encoding="utf-8")
    writer = csv.writer(log)
    if baris_baru:
        writer.writerow(["waktu", "sales_no", "http_status", "kategori", "pesan", "raw"])

    rng = random.Random(state["seed"])
    sumber = aliran_kandidat(args, rng)

    for _ in range(state["attempted"]):
        next(sumber)

    if not args.quiet:
        print(f"Target    : {URL}")
        print(f"Progres   : {state['attempted']}/{args.count} (seed {state['seed']})")
        print(f"Jeda      : {args.sleep:g}s | log -> {args.log} | state -> {args.state}")
        if args.max_runtime:
            print(f"Max runtime: {args.max_runtime:g}s")
        print("-" * 78)

    mulai = time.monotonic()
    status, alasan = "selesai", "count_reached"

    try:
        while state["attempted"] < args.count:
            if args.max_runtime and time.monotonic() - mulai >= args.max_runtime:
                status, alasan = "sebagian", "max_runtime"
                break

            nomor = next(sumber)
            i = state["attempted"] + 1
            try:
                resp = session.post(URL, json={"salesNo": nomor}, timeout=TIMEOUT)
            except requests.RequestException as exc:
                state["attempted"] = i
                state["stats"]["NETWORK_ERROR"] = state["stats"].get("NETWORK_ERROR", 0) + 1
                writer.writerow([datetime.now().isoformat(timespec="seconds"), nomor, "", "NETWORK_ERROR", str(exc), ""])
                log.flush()
                simpan_json(args.state, state)
                if not args.quiet:
                    print(f"[{i:04d}/{args.count:04d}] {nomor} -> GAGAL JARINGAN: {exc}")
                if i < args.count:
                    time.sleep(args.sleep)
                continue

            pesan = ambil_pesan(resp)
            kategori = klasifikasi(pesan, resp.status_code)
            state["attempted"] = i
            state["stats"][kategori] = state["stats"].get(kategori, 0) + 1
            if kategori == "SUCCESS":
                state["found"].append(nomor)
            state["riwayat"] = (state["riwayat"] + [{"n": i, "sales_no": nomor, "kategori": kategori}])[-50:]

            writer.writerow([
                datetime.now().isoformat(timespec="seconds"),
                nomor,
                resp.status_code,
                kategori,
                pesan,
                resp.text.strip()[:500],
            ])
            log.flush()
            simpan_json(args.state, state)

            if not args.quiet:
                print(f"[{i:04d}/{args.count:04d}] {nomor} -> {kategori} ({resp.status_code}) | {pesan}")

            if resp.status_code in (401, 403):
                status, alasan = "gagal", "token_ditolak"
                if not args.quiet:
                    print("\nToken ditolak (401/403). Perbarui LOOP_TOKEN lalu jalankan ulang.")
                break

            if i < args.count:
                time.sleep(args.sleep)
    except KeyboardInterrupt:
        status, alasan = "sebagian", "interrupted"
        print("\nDihentikan oleh user.")
    finally:
        log.close()
        tulis_summary(args.summary, state, args, status, alasan)

    print("-" * 78)
    for nama, jumlah in sorted(state["stats"].items(), key=lambda x: -x[1]):
        print(f"{nama:12} : {jumlah}")
    print(f"Progres  : {state['attempted']}/{args.count} ({alasan})")
    if state["found"]:
        print(f"FOUND    : {', '.join(state['found'])}")
    print(f"Summary  : {args.summary}")

    if alasan == "token_ditolak":
        return 2
    if alasan == "max_runtime":
        return 4
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
