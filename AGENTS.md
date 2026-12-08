# AGENTS.md

Automation untuk `POST https://loop-lite.esb.co.id/api/web/app/reinstatement/process`
dengan `salesNo` yang digenerate (acak / mutasi / daftar), jeda 5 detik antar request.

## File

| File | Isi |
|---|---|
| `reinstatement.py` | script utama, headless + resumable |
| `requirements.txt` | dependency (`requests`) |
| `environment.yaml` | blueprint snapshot Devin Cloud |
| `hasil.csv` | log per request (dibuat saat run) |
| `state.json` | progres kumulatif (dibuat saat run) |
| `summary.json` | ringkasan mesin-terbaca (dibuat saat run) |

## Konfigurasi

| Env | Default | Keterangan |
|---|---|---|
| `LOOP_TOKEN` | wajib | bearer token, boleh dengan/tanpa prefix `Bearer `. Bisa dari env atau file `.env` (gitignored) |
| `LOOP_DATA_GROUP` | `AYAMKEPRABON` | header `DataGroup-Code` |
| `LOOP_SLEEP` | `5` | jeda antar POST dalam detik |

Token di cloud **wajib** dari secret, jangan hardcode atau commit. Untuk lokal, isi `.env`:
```
LOOP_TOKEN=<bearer token>
```
```
devin cloud drs secret-create --key LOOP_TOKEN --from-env LOOP_TOKEN
```

## Cara menjalankan

```bash
python3 -m pip install -r requirements.txt

# acak: prefix + N digit
python3 reinstatement.py --count 100 --prefix SAKELK --digits 12 --sleep 5 --max-runtime 900

# mutasi digit dari nomor contoh
python3 reinstatement.py --count 100 --base SAKTU178807535795 --mutate 2 --max-runtime 900

# daftar nomor nyata
python3 reinstatement.py --count 50 --list-file candidates.txt
```

- `--count` = target **kumulatif**; menjalankan ulang perintah yang sama melanjutkan dari `state.json` tanpa mengulang nomor.
- `--max-runtime` membatasi durasi satu run agar cocok untuk chunk per-session.
- `--reset` menghapus progres dan mulai dari nol.
- `--seed` agar urutan nomor bisa direproduksi.
- `--quiet` untuk log ringkas.

Exit code: `0` selesai, `2` token ditolak (401/403), `4` berhenti karena `--max-runtime` (jalankan lagi untuk lanjut).

## Aturan

1. Jeda minimal 5 detik antar POST. Jangan menurunkan `--sleep` di bawah 5.
2. Jangan menambah paralelisme atau mengubah header/endpoint.
3. Berhenti kalau dapat 401/403 dan minta token baru ke user; jangan retry berulang.
4. Nomor yang sudah dicoba tidak boleh diulang; andalkan `state.json`, jangan hapus tanpa alasan.
5. Jangan commit `hasil.csv`, `state.json`, `summary.json`, atau token.
6. Resume lintas session: `state.json` di-`.gitignore`. Kalau progres harus bertahan setelah session
   berakhir (VM baru dari snapshot), commit `state.json` atau hapus barisnya dari `.gitignore`.

## Laporan yang diharapkan

Baca `summary.json` lalu laporkan: `attempted`/`target`, `stopped_reason`, jumlah per kategori
(`SUCCESS`/`CLAIMED`/`INVALID`/`EXPIRED`/`NETWORK_ERROR`), dan isi `found` kalau ada.

## Prompt untuk session Devin Cloud

```
Jalankan automation reinstatement di repo ini sesuai AGENTS.md.
Target: 300 percobaan, prefix SAKELK, 12 digit acak, jeda 5 detik.
Pecah jadi chunk dengan --max-runtime 900 sampai target tercapai.
Setelah selesai, laporkan summary.json (attempted/target, stats, found, stopped_reason).
Kalau exit code 2, hentikan dan minta token baru; kalau exit code 4, lanjutkan dengan perintah yang sama.
```
