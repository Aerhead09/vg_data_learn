# Altmile Genetic Algorithm (GA) — Status, Hasil & Panduan Lanjut

Dokumen ini khusus membahas optimasi deck **Altmile** menggunakan Genetic Algorithm (GA), termasuk status run terbaru dengan batasan stok kartu (`altmile_ga_nebula2_zero2`) dan cara melanjutkannya.

---

## 1. Arsitektur & File GA Altmile

- **CLI Runner:** [run_ga.py](../run_ga.py)
  - Flag utama: `--pop-size` (`24`), `--generations` (`25`), `--elitism` (`3`), `--mutation-rate` (`0.30`), `--hypermutation-rate` (`0.55`), `--crossover-rate` (`0.75`), `--patience` (`6`), `--stage1-matches` (`80`), `--stage2-matches` (`220`), `--top-k` (`6`), `--min-wr-weight` (`0.20`), `--seed` (`42`), `--workers`, `--opponents`.
  - Flag batasan & output kustom:
    - `--max-copies "<Nama Kartu>=<Max>"` (bisa diulang untuk beberapa kartu)
    - `--profile-key <key>` (key yang disimpan/di-upsert ke `data/decks/altmile.json`)
    - `--history-filename <file.json>` (disimpan ke `reports/<file.json>`)
- **Gene Space & Meta Opponents:** [gene_space.py](../ga/gene_space.py) (`FIXED_MAIN_DECK_CORE`, `OVERTRIGGER_CHOICES`, `REGALIS_PIECE_CHOICES`, `DEFAULT_META_OPPONENTS`, `FLEX_GENE_SPECS`).
- **Representasi & Legality:** [chromosome.py](../ga/chromosome.py) (`AltmileChromosome`, `validate_legality`, `load_unique_altmile_seeds` dengan dukungan `max_copy_overrides`).
- **Operator GA:** [operators.py](../ga/operators.py) (`repair_chromosome`, `random_chromosome`, `crossover`, `mutate`, `initialize_population` — seluruhnya menghormati `max_copy_overrides`).
- **Optimizer Loop & Warm-Start:** [reporter.py](../ga/reporter.py) (`AltmileGAOptimizer`).
  - `load_warm_start_seeds` otomatis memuat semua profile dari [altmile.json](../data/decks/altmile.json), sehingga hasil GA sebelumnya otomatis ikut jadi seed awal run berikutnya (setelah di-repair bila ada `--max-copies`).
  - `rotate_seeds_per_gen` default-nya `False` (CRN tetap memakai `--seed` yang sama per generasi).
- **Unit Test:** [test_ga_altmile.py](../tests/test_ga_altmile.py) (7 Gate, termasuk Gate 7 untuk `max_copy_overrides`). Verifikasi terakhir bersama [test_altmile_legality.py](../tests/test_altmile_legality.py): **13 tests OK**.

---

## 2. Status Champion Terbaru (`altmile_ga_nebula2_zero2`)

### Batasan Stok Kartu (`max_copy_overrides`)
- `G3 Nebula Knight Order (Path)` <= `2`
- `G2 Knight of Starry Skies, Zero (Gallatin)` <= `2`

### Command Run Terakhir
```bash
python run_ga.py --pop-size 24 --generations 12 --patience 6 --stage1-matches 80 --stage2-matches 220 --top-k 6 --workers 10 --max-copies "G3 Nebula Knight Order (Path)=2" "G2 Knight of Starry Skies, Zero (Gallatin)=2" --profile-key altmile_ga_nebula2_zero2 --history-filename altmile_ga_nebula2_zero2_history.json
```

### Perbandingan Singkat Baseline vs Constrained GA
- **`altmile_ga_champion_v2` (tanpa limit stok, `4x Nebula`, `3x Zero`):** Fitness `52.90%` | Mean WR `57.29%` | Min WR `35.33%` ([altmile_ga_evolution_history.json](../reports/altmile_ga_evolution_history.json))
- **`altmile_ga_nebula2_zero2` G11 (`1x Lien`):** Fitness `54.21%` | Mean WR `57.76%` | Min WR `40.00%`
- **`altmile_ga_nebula2_zero2` G12 (`1x Oriflamme` — Champion Tersimpan):** Fitness `54.30%` | Mean WR `58.38%` (`1st: 55.14%`, `2nd: 61.62%`) | Min WR `38.00%` ([altmile_ga_nebula2_zero2_history.json](../reports/altmile_ga_nebula2_zero2_history.json))

### Decklist Champion (`altmile_ga_nebula2_zero2`)
Tersimpan di [altmile.json](../data/decks/altmile.json):
- **Starter:** `G0 Flash Knight, Millius`
- **Ride Deck:** `G1 Knight of Thin Moon, Felax`, `G2 Knight of Absolute Blade, Livarot`, `G3 Blue Sky Knight, Altmile`
- **G-Deck:** `4x G4 Shrouded Divine Knight, Gablade`, `4x G4 Aerial Divine Knight, Altmile`
- **Main Deck (50):**
  - `3x G3 Blue Sky Knight, Altmile`
  - `4x G3 Knight of Great Spear (G2 in Deck/Drop)`
  - `2x G3 Nebula Knight Order (Path)` *(locked <= 2)*
  - `1x G2 Protection Twincast (Regalis Piece)`
  - `3x G2 Knight of Absolute Blade, Livarot`
  - `3x G2 Soaring Knight, Whitfred`
  - `2x G2 Knight of Starry Skies, Zero (Gallatin)` *(locked <= 2)*
  - `1x G2 Knight of Divine White, Yscudyyd (Ace)`
  - `1x G2 Forefront Oriflamme (Sworn Battle Flag)`
  - `4x G2 Knight of Twin Sword (10k Shield)`
  - `4x G1 Laurel Knight, Sicilus`
  - `1x G1 Lustration Dragon`
  - `1x G1 Brilliant Dragon, Bradiark`
  - `3x G1 Sentinel (PG)`
  - `1x G1 Elementaria Sanctitude (PG)`
  - `8x G0 Critical Trigger`
  - `3x G0 Effect Front Trigger (20k Shield)`
  - `4x G0 Heal Trigger`
  - `1x G0 OverTrigger: Meridzanblia`

### Trajektori & Performa Matchup (`G01` -> `G12`)
- `G01–G03`: `fit=52.82%`, `mean=56.52%`, `min=38.00%` (`seed:altmile_ga_champion_v2`)
- `G04`: `fit=53.15%`, `mean=57.19%`, `min=37.00%` (`cx_g3`)
- `G05`: `fit=53.00%`, `mean=57.67%`, `min=34.33%` (`mut_g4`, `stag=1`)
- `G06–G11`: `fit=54.21%`, `mean=57.76%`, `min=40.00%` (`1x Lien`), `hypermutation` aktif di `G09–G11` (`stag=3..5`)
- `G12`: `fit=54.30%`, `mean=58.38%`, `min=38.00%` (`cx_g11`, `stag=0`) — menukar `1x Lien` menjadi `1x Oriflamme` tepat di generasi terakhir

| Lawan (300 match/lawan) | WR G11 (`1x Lien`) | WR G12 (`1x Oriflamme`) | 1st WR (G12) | 2nd WR (G12) | Avg Turns (G12) |
|---|---:|---:|---:|---:|---:|
| `rezael_veritas` | 40.00% | 38.00% | 45.33% | 30.67% | 9.89 |
| `varga_tensei` | 48.00% | 49.00% | 47.33% | 50.67% | 9.16 |
| `zerith_mirazh` | 60.67% | 60.33% | 63.33% | 57.33% | 10.59 |
| `liciafell_1zqj8c` | 71.67% | 73.67% | 68.00% | 79.33% | 11.08 |
| `seraph_snow_wet16` | 48.67% | 50.33% | 42.00% | 58.67% | 9.94 |
| `chronojet_1bmmf2` | 71.00% | 73.67% | 58.67% | 88.67% | 10.46 |
| `lubna_santhi_2f596g` | 64.33% | 63.67% | 61.33% | 66.00% | 10.36 |

---

## 3. Kenapa Masih Bisa Di-GA Lagi

1. **Baru Memecahkan Plateau di Generasi ke-12 (`G12`):** Run sebelumnya terhenti bukan karena early-stop stagnan, melainkan karena `--generations 12` habis tepat saat `cx_g11` mematahkan plateau `G06–G11` dan me-reset `stag=0`.
2. **Populasi Akhir Masih Beragam:** Di `G12`, kandidat `#2` (`1x Lien`, `fit=54.21%`, `min=40.00%`) dan `#3` (`1x FireRegalis`, `2x Bradiark`, `4x Whitfred`, `fit=53.76%`, `min=39.67%`) masih bertahan di top ranks.
3. **Warm-Start Otomatis Aktif:** Profile `altmile_ga_nebula2_zero2` sudah ada di [altmile.json](../data/decks/altmile.json), sehingga run GA berikutnya langsung memulai dari list champion ini.
4. **Catatan Evaluasi:** Karena `rotate_seeds_per_gen=False` (`--seed 42`, total `300` match/lawan), perbedaan tipis `G12` (`54.30%`, Min `38%`) vs `G11` (`54.21%`, Min `40%`) bisa diuji ulang dengan mengganti `--seed`, menambah `--stage2-matches`, atau menaikkan `--min-wr-weight` bila ingin memprioritaskan matchup `rezael_veritas`.

---

## 4. Prompt Siap Pakai untuk Percakapan Baru

```text
@strategy/AltmileGA.md Lanjutkan optimasi GA Altmile dari champion `altmile_ga_nebula2_zero2` dengan aturan wajib:
- Tetap kunci `G3 Nebula Knight Order (Path)=2` dan `G2 Knight of Starry Skies, Zero (Gallatin)=2` via `--max-copies`.
- Jalankan `run_ga.py` dengan `--pop-size 32 --generations 25 --patience 8 --stage1-matches 100 --stage2-matches 300 --top-k 6 --workers 10` (gunakan `--seed 101` supaya tidak overfit ke seed 42).
- Simpan ke profile baru (misal `--profile-key altmile_ga_nebula2_zero2_r2` dan `--history-filename altmile_ga_nebula2_zero2_r2_history.json`) agar hasil lama tetap bisa dibandingkan.
- Setelah selesai, tampilkan perbandingan decklist, fitness, mean WR, min WR, dan per-matchup melawan champion G12 sebelumnya.
```
