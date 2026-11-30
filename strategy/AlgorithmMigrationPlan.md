# Rencana Migrasi Arsitektur AI, Heuristik & Algoritma Optimasi

Dokumen ini merangkum rencana migrasi bertahap untuk berevolusi dari **heuristik manual per-deck (`heuristics/<archetype>/`) + GA komposisi deck (`ga/`)** menuju arsitektur yang **tidak mewajibkan penulisan AI panjang setiap kali menambah deck baru**, tanpa melakukan *big-bang rewrite* yang merusak stabilitas simulator dan test suite.

---

## 1. Diagnosis Arsitektur Saat Ini

Saat ini sistem memiliki pembagian modul yang rapi untuk simulasi dan GA deck-building, tetapi masih menyimpan *bottleneck* skalabilitas pada layer kebijakan pemain (*policy*):

1. **Pencampuran *Card Mechanics* dan *Decision Policy*:**
   - Di database kartu (`data/cards/`), field `"effects"` masih berupa teks deskripsi (`effects_lang`), belum berupa efek terstruktur yang dapat dieksekusi langsung oleh engine.
   - Akibatnya, implementasi efek kartu spesifik (`[ACT]`, `[AUTO]`, `[CONT]`) sekaligus logika pengambilan keputusannya (`if/else` kapan harus call, serang, atau guard) sama-sama ditulis manual di `heuristics/<archetype>/` (15 arketipe × 5 file mixin fase).
2. **Duplikasi Logika Universal di Setiap Arketipe:**
   - Mayoritas keputusan Vanguard sebenarnya bersifat *deck-agnostic* (matematis & umum): **Guard Step** (*1-to-pass / 2-to-pass / PG / Intercept*), **Attack Sequencing** (urutan VC vs RC), **Boost Assignment**, dan sebagian besar **Mulligan / Stride Discard**.
   - Meski sebagian sudah dipusatkan di [`BaseDeckPolicy`](../heuristics/base_policy.py), banyak arketipe masih menulis ulang logika serupa per-file.
3. **Engine Loop Bersifat Prosedural (Callback-Driven):**
   - [`HeuristicPolicyEngine`](../core/orchestrator.py) menjalankan `run_full_game()` secara lurus dari Turn 1 hingga selesai sambil memanggil hook pada `BaseDeckPolicy`.
   - Model ini sangat cepat untuk simulasi Monte Carlo, tetapi belum memiliki antarmuka `clone_state() -> get_legal_actions() -> step(action)` untuk *tree search* penuh lintas-turn.
4. **GA Saat Ini Masih Mengoptimasi Deck Secara Terpisah:**
   - [`GenericGAOptimizer`](../ga/optimizer.py) + [`TwoStageGAEvaluator`](../ga/evaluator.py) sudah matang untuk mencari komposisi 50 kartu (CRN, Two-Stage Racing, L1 diversity, hypermutation, holdout validation), tetapi:
     - Setiap kandidat baru masih membutuhkan simulasi Monte Carlo penuh.
     - Fungsi fitness masih skalar tetap (`0.80 * Mean WR + 0.20 * Min WR`).
     - Cara bermain (*heuristics*) tetap statis meskipun komposisi deck berubah.

---

## 2. Arsitektur Target (Pemisahan 4 Layer)

```mermaid
flowchart TB
    L4["Layer 4: Optimizer (ga/) - Surrogate GA, NSGA-II, Co-Evolution"] --> L3
    L3["Layer 3: Universal Decision Engine - Math Guard Solver, Shallow Search, V(state)"] --> L2
    L2["Layer 2: Card Mechanics - Thin Deck Hooks and Legal Actions"] --> L1
    L1["Layer 1: Core Engine and CR 4.59 Orchestrator (core/)"]
```

| Layer | Tanggung Jawab | Perubahan dari Kondisi Sekarang |
|---|---|---|
| **Layer 1: Core & Rules** | Aturan CR 4.59, perpindahan zona, `check_timing()`, telemetri. | Tetap di [`core/engine.py`](../core/engine.py) & [`core/orchestrator.py`](../core/orchestrator.py); ditambah utilitas *state snapshot/clone* ringan untuk lookahead lokal. |
| **Layer 2: Card Mechanics** | Mendefinisikan **apa yang bisa dilakukan kartu** (*legal actions* / resolusi skill unik), bukan strategi kapan memakainya. | Deck baru cukup mendaftarkan efek skill uniknya (atau *Effect DSL* bertahap), tanpa menulis ulang logika guard/attack/mulligan. |
| **Layer 3: Universal Policy** | Satu otak yang sama untuk memainkan **semua arketipe** lewat solver matematis, bobot terparameterisasi $\theta$, dan fungsi nilai `V(state)`. | Menggantikan *if/else* strategi yang berulang di `heuristics/<archetype>/`. |
| **Layer 4: Optimization** | Mengoptimasi decklist (`ga/`), parameter kebijakan ($\theta$), dan Pareto trade-off. | Upgrade bertahap ke *Surrogate-Assisted GA*, *NSGA-II*, dan *Co-Evolution*. |

---

## 3. Roadmap Migrasi Bertahap (Non-Destructive)

Prinsip utama migrasi: **tetap jalankan simulasi lewat [`HeuristicPolicyEngine`](../core/orchestrator.py) (`run_full_game`) dan jaga seluruh test suite (`tests/`) tetap hijau di setiap fase.**

### Fase 0 — Baseline Lock & State-Action Telemetry *(Persiapan)*
- **Tujuan:** Memastikan seluruh test suite (`python -m unittest discover -s tests -p "test_*.py"`) lulus sebagai *regression gate* dan menyiapkan pencatatan fitur state per turn.
- **Tugas:**
  1. Tambahkan logger opsional berbiaya nol (hanya aktif saat flag logging dinyalakan) untuk merekam snapshot fitur universal per turn/decision point (`turn`, `damage_diff`, `hand_count`, `hand_shield`, `board_power`, `cb_avail`, `sb_avail`, `energy`, `triggers_left`, `winner`).
  2. Kumpulkan dataset log awal dari matchup antar-deck yang sudah ada untuk melatih baseline `V(state)` dan *surrogate model* pada fase berikutnya.

### Fase 1 — Universalize Fase Matematis di `BaseDeckPolicy` *(Dampak Terbesar, Risiko Terkecil)*
- **Tujuan:** Memangkas 60–80% kode duplikat di `heuristics/<archetype>/` tanpa membongkar [`core/orchestrator.py`](../core/orchestrator.py) maupun kontrak [`EngineAPI.md`](EngineAPI.md).
- **Fase 1A — Pondasi & Pilot (1–2 Arketipe):**
  1. Bangun **`UniversalGuardSolver`** di [`BaseDeckPolicy`](../heuristics/base_policy.py):
     - Hitung probabilitas trigger tersisa di deck lawan (*hypergeometric / exact remaining trigger count* dari `damage`, `drop`, `bind`, `soul` yang terlihat).
     - Selesaikan kombinasi guard optimal (*no-guard*, *1-to-pass*, *2-to-pass*, *PG/Sentinel*, *Blitz Order*, *Intercept*) berbasis skor pengorbanan kartu terendah + parameter toleransi risiko (`guard_aggression`).
  2. Bangun **`UniversalBattlePlanner`**:
     - Tentukan urutan serangan (`pick_next_attacker_slot`) dan alokasi boost (`should_boost_attack`) berbasis kalkulasi *shield pressure*, intercept baiting, dan *check lethal*.
  3. Bangun **`UniversalMulliganHelper`**:
     - Evaluasi keep/put-back berdasarkan target kurva grade `G1 -> G2 -> G3`, keberadaan ride target/piece wajib, dan nilai shield.
  4. Uji pada **1–2 arketipe percontohan** dan jalankan benchmark Monte Carlo (`run.py`, 1.000 match) untuk memastikan win rate **minimal setara atau lebih baik** dari heuristik manual lama.
- **Fase 1B — Migrasi Massal 15 Arketipe:**
  - Hapus override duplikat di `guard_and_defense.py`, `battle_phase.py`, dan `mulligan_and_discard.py` pada sisa arketipe sehingga file per-deck hanya menyimpan hook unik kartu arketipe tersebut.

### Fase 2 — Parameterized Policy, Surrogate GA & NSGA-II *(Upgrade `ga/`)*
- **Tujuan:** Menghilangkan *magic numbers* hardcoded dan mempercepat/memperkaya optimasi GA di `ga/`.
- **Tugas:**
  1. **Parameterized Heuristic Vector ($\theta$):** Ekstrak threshold universal pada `BaseDeckPolicy` (bobot nilai 1 damage vs 1 hand card, ambang agresivitas guard, nilai resource CB/SB/Energy) menjadi objek konfigurasi/vektor $\theta$ yang dapat dioptimalkan via **Optuna (TPE)**, **CMA-ES**, atau **co-evolution** bersama kromosom deck.
  2. **Surrogate-Assisted GA (Random Forest / LightGBM):** Latih model tabular dari fitur statis deck (kurva grade, rasio trigger, jumlah role) dan arsip `reports/*_history.json` untuk menyaring kandidat lemah sebelum evaluasi Stage 1.
  3. **Multi-Objective GA (NSGA-II):** Ganti atau lengkapi skalarisasi tetap `0.80 * mean_wr + 0.20 * min_wr` di [`compute_aggregate_fitness`](../ga/evaluator.py) dengan Pareto front `(mean_wr, min_wr)` agar trade-off antar build terlihat jelas.

### Fase 3 — Dekoupling *Card Effect Primitives* & *Shallow Lookahead Search* *(Jangka Panjang)*
- **Tujuan:** Membuat penambahan deck baru benar-benar bersifat deklaratif (cukup daftar kartu + efek, tanpa AI manual) dan meningkatkan kecerdasan Main Phase / Battle Phase.
- **Tugas:**
  1. **Structured Effect Primitives (Bertahap):** Mulai dari kartu-kartu umum/baru, representasikan skill `[ACT]` / `[AUTO]` sebagai primitif terstruktur (`cost`, `condition`, `effects` di registry/JSON) alih-alih menulis fungsi prosedur baru untuk setiap kartu.
  2. **State Snapshot & `step(action)` Wrapper:** Tambahkan kemampuan snapshot/clone ringan pada [`VanguardGameEngine`](../core/engine.py) dan pecah titik keputusan di [`core/orchestrator.py`](../core/orchestrator.py) menjadi `get_legal_actions()` + `step(action)` sambil tetap mempertahankan `run_full_game()` sebagai wrapper agar seluruh CLI (`run.py`, `run_ga.py`) dan test lama tetap kompatibel.
  3. **1–2 Turn Shallow Search (ISMCTS / Rollouts) + Tabular `V(state)`:** Terapkan lookahead selektif pada Battle Phase (urutan serangan & skill on-attack) serta Guard Step menggunakan `V(state)` ringan berbasis CPU.

---

## 4. Strategi Eksekusi Agent (Single-Agent vs Antigravity Orchestrator)

Karena perubahan di proyek ini terbagi menjadi bagian yang saling terkait erat (*core contracts*) dan bagian yang berulang di 15 arketipe (*fan-out migration*), eksekusi dibagi menjadi dua mode kerja:

| Tahap Pekerjaan | Mode yang Disarankan | Alasan Teknis |
|---|---|---|
| **Desain Kontrak, Fase 0, Fase 1A (Core + 1–2 Pilot Deck), Fase 2 Core GA, Fase 3 Engine Refactor** | **1 Agent High-Reasoning** (`/plan` / `/grill-me`) | Perubahan di `core/`, `BaseDeckPolicy`, dan `ga/` saling terikat ketat; satu konteks penuh mencegah bentrok API antar-modul dan menjaga aturan CR 4.59 tetap konsisten. |
| **Fase 1B (Migrasi Massal sisa ~13 arketipe di `heuristics/` & test terkait)** | **Antigravity Swarm / Orchestrator** (`/teamwork`) | Pekerjaan bersifat paralel per arketipe (`share` workspace per batch 2–3 arketipe), sementara Coordinator mengunci kontrak `BaseDeckPolicy` dan Verifier menjalankan full test suite di akhir. |

---

## 5. Gate Verifikasi di Setiap Fase

Setiap PR / milestone migrasi dianggap selesai (*Done*) hanya jika memenuhi seluruh gate berikut:

1. **Automated Test Gate:** Seluruh unit, mechanics, legality, GA framework, dan database integrity tests lulus:
   ```bash
   python -m unittest discover -s tests -p "test_*.py"
   ```
2. **Determinism Gate:** `run.py` dan `run_ga.py` dengan `--seed` yang sama harus menghasilkan hasil yang 100% identik (*bit-for-bit reproducible*).
3. **Non-Regression Benchmark Gate:** Saat memigrasikan suatu arketipe ke solver universal (Fase 1), jalankan simulasi Monte Carlo (minimal 1.000 match dengan 50/50 Going First/Second) melawan baseline heuristik lama—win rate tidak boleh turun signifikan di luar margin noise statistik.
