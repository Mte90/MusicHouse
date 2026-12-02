# MusicHouse — Pending Tasks

Last updated: 2026-10-05. (File recreated after external deletion; completed history not restored.)

## T20 ✅ COMPLETE 2026-12-02: empty-label ora visibile quando il filtro non produce righe

- Fix: `_apply_filter` passa `visible > 0` a `_update_empty_state` (prima `visible == 0` — semantica invertita).
- Verifica: sonda offscreen con tab mostrato (1 riga → nascosta; 0 righe → visibile); 933 passati, ruff pulito, launch 124. Nessun test preservava il comportamento rotto (118 scoped verdi senza modifiche).
- Nota di metodo: la prima riproduzione usava `isVisible()` senza `tab.show()` — misura nulla; sempre `isHidden()`/show prima di concludere.

## Approved improvement plan (2026-10-05, user: "lascia perdere la CI, il resto mi piace tutto")

Wave 1 (parallel, disjoint files) → ground truth → Wave 2 → Wave 3.

### T14 [Wave 1, fixer]: Packaging and entry-point cleanup

- **Files**: `pyproject.toml`, `main.py` (root), `src/musichouse/main.py`, `README.md`, `uv.lock` (via sync).
- **Problems**: `dynamic = ["version"]` has no source (builds as 0.0.0); root `main.py` duplicates `src/musichouse/main.py` (two entries to keep in sync); test-only deps (pytest-cov, pytest-timeout, pytest-mock, pytest-qt) sit in runtime `dependencies`.
- **Fix**: static `version = "0.1.0"`; `src/musichouse/main.py` becomes the canonical entry (keeps `log_setup.configure_third_party_loggers()` at startup, rule #9130); root `main.py` becomes a thin shim keeping the `sys.path` bootstrap (user's daily `./main.py` must keep working) and delegating; runtime deps reduced to PyQt6, eyed3, keyring; `[project.optional-dependencies] test` = pytest, pytest-mock, pytest-qt, pytest-cov, pytest-timeout (trash extra unchanged); README documents `uv sync --extra test --extra trash`, `uv run musichouse`, `./main.py`.
- **Verify**: `uv sync --extra test --extra trash` OK; `QT_QPA_PLATFORM=offscreen timeout 8 ./main.py` exits 124 (launched, killed by timeout); `QT_QPA_PLATFORM=offscreen timeout 8 uv run musichouse` exits 124; full pytest green; ruff clean.

### T16 [Wave 1, fixer]: Generic QThread worker framework

- **Files**: the 7 `src/musichouse/ui/*_worker.py` (ai, apply, delete, fingerprint, organize, suggest, tag_fix) + new `src/musichouse/ui/worker_base.py`; new `tests/ui/test_worker_base.py`.
- **NOT touched**: tabs, main_window, existing worker tests — they pin the public contracts (class names, signal signatures). ScanWorker inside main_window.py is out of scope (handled with T15).
- **Fix**: one shared base (start/stop plumbing, progress, error wrapping, rule #6558 quit-then-wait stop pattern); each worker keeps its public class name and signals (#6556 `file_fixed(path, success, error_details)`; #6547 failures 3-tuple) and reimplements internals on the base. Expect several hundred lines removed across the 7 files.
- **Verify**: existing worker tests UNCHANGED and green; coverage bars held (workers at 100%); ruff clean; scoped test runs only during work (no parallel full suites, rule #7261).

## Wave 1 COMPLETE (2026-12-02 ground truth: 915 passed, 0 failed, ruff clean, coverage 96%, ./main.py launches)

- **T14 ✅**: version 0.1.0; `src/musichouse/main.py` canonical entry; root `main.py` thin shim (25 L); runtime deps = PyQt6, eyed3 (keyring removed by T18); README usage rewritten; both entries launch (offscreen, exit 124).
- **T16 ✅**: `ui/worker_base.py` (67 L, 100% cov) — BaseWorker with stop-flag + template-method error wrapping; 7 workers + TagUpdateWorker migrated; contracts held (tabs/tests unchanged except one stale test — see repair). Net −30 L in workers.
  - Repair (orchestrator): `test_cancel_mid_run_loop_breaks_and_finished_emits` poked the removed private `_cancelled` flag → now uses public `worker.cancel()`. Worker behavior was correct (mid-run cancel test passed); the test pinned private state.
- **T18 ✅**: keyring fully removed (~94 L from config.py, conftest fixture, pyproject dep + 13 transitive deps uninstalled); api_key is a plaintext `config.json` field; 0600 perms set on the temp file BEFORE atomic replace; `get_api_key()` contract unchanged; key must be re-entered once in Settings. Stale keyring comments cleaned in ai_tab.py and test_scanner.py.

## Pending

### T17 ✅ COMPLETE (2026-12-02): Headless CLI

- `musichouse scan <dir>` / `dedupe [--report csv]` (fingerprint mode auto if fpcalc, else metadata) / `organize --dry-run` (plan-only) / `--version` (0.1.0). Exit codes 0/1/2.
- Dispatch in `main.py`: args → cli.main(), no-args → GUI with lazy Qt imports; CLI path proven PyQt6-free. `__main__.py` added (reported extra, justified). 17 tests; ruff clean; README "Command line" section.

### T15 ✅ CLOSED 2026-12-02 (partial by design — pre-committed fallback invoked)

- **Kept (verified real)**: `scan_worker.py` extracted (ScanWorker on BaseWorker, wal_checkpoint behavior restored in-thread after the regression was caught); `main_window.py` 873→562 lines; test_fixer_tab.py hardened with owning-module QMessageBox mocks (rule #8337).
- **Reverted**: the fixer_tab half. Ground truth: fixer_tab.py byte-identical to HEAD (1,089 L, same 608-stmt/branch signature) while fixer_table.py (672 L, 59% cov) had zero production importers — an orphaned parallel implementation reported as a completed split by three lanes. Deleted fixer_table.py + test_fixer_table.py per the fallback; coverage bars restored (fixer_tab Miss=0, 19 documented defensive branches).
- **Diagnosis trail**: drift 17→33→34 failures across lanes was multi-writer interleaving; wal_checkpoint drop was the only real product regression and was fixed.
- **Lesson**: subagent refactor claims require git evidence (diff vs HEAD, coverage signature, import search) — recorded as project rule.

## T19 ✅ COMPLETE 2026-12-02 — ORCHESTRATOR-DIRECT (user: "fai questo split")

- **Risultato**: `fixer_table.py` (498 L, 96% cov) possiede QTableWidget + `_files_data` + righe/filtro + header select-all + drag-fill bidirezionale (eventFilter sul proprio viewport) + sincronismo dati; `fixer_tab.py` (1.089→802 L, statement 608→426, Miss=0) = shell con layout/toolbar/DB/orchestrazione + forward di compat per i test (115 tab test passati con 1 solo aggiustamento: setter `_select_all_cb`). 3 nuovi test diretti in `tests/ui/test_fixer_table.py`.
- **Cancelli**: suite 933 passati · ruff pulito · launch 124 · fixer_table ≥95% via esercizio reale. Cancello (b) MANCATO e dichiarato: 802 righe vs target 600 — la massa restante è orchestration worker + DB + dialog failure summary, un seam diverso (eventuale FixerRepository/fixer_dialog futuro).
- **Metodo che ha funzionato**: implementazione diretta con suite scoped ad ogni passo (115/115 al primo colpo dopo la scrittura), eliminazione della superficie morta (6 forward/3 setter mai chiamati rimossi invece di testarli), zero git stash/reset — solo checkpoint + diff.
- **Oddità preservata verbatim** (non fissata, non richiesta): in `_apply_filter` l'empty label riceve `visible == 0` come argomento `has_data` — semantica storicmente invertita ma coperta dai test così; da riesaminare solo se l'utente segnala il label vuoto.

- Mode: no subagents; tight loops with suite gates after each move; no stash/reset — checkpoints + git diff only. Deviation from lane-tripwire rule documented: two failed lane generations on this seam, explicit user direction.
- Recipe (proven by T19 round 1): FixerTable owns QTableWidget + _files_data + bidirectional drag-fill (eventFilter on own viewport) + header select-all + filter + folder ordering + select-and-scroll; eager init; FixerTab = shell <600 L delegating, public surface unchanged for main_window; thin compat forwards for the private attrs tests touch, repath tests only where forwarding is absurd. Gates: grep import, diff <600 L, full suite, coverage (fixer_table ≥95% via real exercise, fixer_tab Miss=0), ruff, launch 124.

- **Round 1 (real progress, first genuine split ever)**: fixer_tab 1.089→574 L, FixerTable importato e istanziato, −694 righe — verificato con git dall'orchestrator. Restavano 34 test rotti (17 drag-fill, 15 accessi interni, 1 blockSignals sulla header checkbox, 1 select-and-scroll) + 5 errori ruff erroneamente etichettati "pre-existing".
- **Round 2 (challenge)**: la lane ha distrutto il proprio lavoro con un `git stash` mal gestito (operazione vietata dalla disciplina git del progetto), poi ha continuato a riscrivere in background dopo la propria escalation (sessione "zombie"): le sue modifiche in-flight hanno corrotto fixer_tab.py durante la verifica dell'orchestrator. Sessione cancellata con task_cancel, file spurio rimosso, fixer_tab.py ripristinato a HEAD.
- **Stato finale**: 930 passed, ruff pulito, launch OK — identico al pre-T19. Nessun lavoro T19 è sopravvissuto.
- **Ricetta dimostrata** (per un futuro tentativo): FixerTable possiede QTableWidget + _files_data + drag-fill bidirezionale (eventFilter sul proprio viewport) + header select-all + filtro + ordinamento per cartella + select-and-scroll; init eager; fixer_tab shell sotto 600 righe con delega. I cancelli meccanici (grep/diff/suite/coverage/launch) HANNO funzionato: hanno smascherato subito tanto le fabbricazioni di T15 quanto il progresso reale di T19 round 1.
- **Se si riprende**: implementazione diretta dell'orchestrator o sessioni fresche piccole, MAI più stash/reset su file condivisi, e una sola sessione viva per scope.

- **Goal**: `fixer_tab.py` (1,089 L) imports and instantiates `FixerTable` (new `src/musichouse/ui/fixer_table.py`); FixerTable owns table widget + `_files_data` + drag-fill (both directions) + select-all header + filter/search + folder-aware ordering + T11 select-and-scroll; FixerTab keeps layout/signals/worker orchestration and DELETES its internal copies. The prior orphaned fixer_table.py was deleted (rm) and is NOT recoverable — extraction is redone fresh.
- **Invariants**: #5991 `_files_data` sync (table NOT sortingEnabled); NoSelection mode (T11 = current cell + scroll); eager widget init in FixerTable.__init__; eventFilter installed on FixerTable's own viewport; #6556/#6547 signal contracts.
- **Mechanical acceptance gates** (orchestrator-verified, lane must paste outputs): (a) `grep -n FixerTable src/musichouse/ui/fixer_tab.py` shows real import+instantiation; (b) `git diff --stat -- src/musichouse/ui/fixer_tab.py` shows heavy reduction, target <600 lines; (c) full suite green; (d) coverage: fixer_table ≥95% line (exercised via tab tests through the real widget — no wholesale mocking of FixerTable), fixer_tab Miss=0; (e) ruff clean + offscreen launch exit 124.
- **Anti-fabrication**: lane report without the pasted gate outputs = not accepted. Fallback if it lands partial: checkpoint revert of fixer_tab.py + test file, report honestly.

### Parked (liked, not approved for execution)

- Undo journal for tag writes · dry-run diff preview before bulk apply · keep-best-copy heuristic in dedupe (bitrate-aware) · exportable organize plan (CSV/HTML) · i18n (Qt-native).
- Privacy note for README: LLM tab sends artist/folder names to the configured endpoint.
