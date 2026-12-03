# MusicHouse — Pending Tasks

Last updated: 2026-10-05. (File recreated after external deletion; completed history not restored.)

## Batch 2026-12-03 — CHIUSO: 1102 test verdi, ruff pulito, launch ok, TOTAL 95%

- R1✅(ricerca AI) T22✅ T23✅ T24✅ T25✅ T26✅ T27✅ T29✅ T30✅ + chiusura coverage (2 lane + passaggio inline orchestrator).
- Coverage finale: ai_client 97% · undo 97% · fixer_repository 100% · fixer_dialogs 100% · organizer 95% — sopra barra. Documentate sotto barra: fixer_tab Miss=3 e fixer_table Miss=13 (wrapper difensivi/compat, giustificati), duplicates 92% (fixture mp3 senza audio_properties reali — limite storico).
- Fix strutturali del batch: send2trash promosso a dipendenza runtime (l'extra `trash` è stato la causa di DUE rotture venv per sync senza extra — eliminato, README aggiornato); allineato il gestore ConnectionRefusedError agli altri handler (il suo ramo retry era morto per costruzione, il messaggio scartava il codice di stato).
- Le scuse "pytest-cov + mocking" e "pre-existing failures" delle lane sono state smontate entrambe dalla ground truth orchestrator (fixer_dialogs 100% nella suite completa; i falliti erano la race con la lane in volo).

### Ultima in coda: T28 i18n

- Ground truth orchestrator: 1 test fallito (mock firma `genres` — fixato), 6 lint autofissati, bench 12k apply_filter 0,003s (~100×).
- Cancello <600 righe DICHIARATO NON RAGGIUNTO: fixer_tab 722 righe fisiche ma 383 statement (era 426 pre-T22) — dopo forward di compat e lettura modello, il conteggio righe ha perso significato; coesione e statement calano. Non si insegue più.
- Coverage residua del batch (in chiusura): undo 54%→(test in-process, i CLI girano in subprocess invisibili alla coverage), ai_client 76%→retry/batching, fixer_table 93%, duplicates 90%, organizer 92%, fixer_repository 96%.

### In volo: chiusura coverage core (ses_dc4eb2e53ffe) ∥ T25 UX fixer (ses_dc4eae6f1ffe)
- T25 = filtro cartella + Fix&Next + dry-run anteprima Auto-Fix + pulsante Undo Last Fix + copertura fixer_tab/table a barra.

### Coda: T28 i18n (ULTIMA, dopo T25)

### T29 [Wave 1bis, fixer, DA R1]: fix critici lato AI (sicurezza + error path)
1. Contenimento percorsi LLM in ApplyWorker (base_path, reject fuori-libreria e destinazioni esistenti) — apply_worker.py:46-51, organize_tab.py:35,245-263.
2. Attrità segnale error SuggestWorker (2 arg) vs slot _on_suggest_error (1 arg) → TypeError silenzioso; fallback no-key restituisce dict dove serve list (ai_client.py:274-280 vs 65-66) → fail-fast tipizzato con messaggio "set API key".
3. Test connessione senza chiave → fallire, non "Connected ✓" (settings_dialog.py:193-199, ai_client.py:83-96).
4. Refresh client Organize su settings_saved (main_window.py:234-236,342; pattern ai_tab.py:151-159).
5. Organize: propagare l'errore AI invece di "Analysis complete." vuoto (ai_client.py:270-272, organize_worker.py:93-113, slot esiste organize_tab.py:221-225).
6. Cosmetico: bottone duplicato ai_tab.py:73-76.
File: apply_worker, organize_tab/worker, suggest_worker, ai_tab, ai_client, settings_dialog, main_window + test. NIENTE cli.py (T23) né fixer (T22).

### T30 [Wave 2, dopo T29 — condivide ai_client.py]: robustezza/qualità AI
- Retry/backoff + lettura body errore + log usage (pattern musicbrainz_client.py:139-152); max_tokens; generi MB nel prompt suggest; prompt organize limitato (top-N per cartella); batching seed con fallback per-seed; wiring cache similar_artists nel flusso Get Similar; riuso connessione cache per seed.

### Vincoli wave (invariati) fixer_chain seriale T22→T24→T25 (stessi file); T28 i18n per ULTIMA (wrappa tutte le UI); ogni lane = cancelli meccanici + evidenza git; ground truth orchestrator tra le wave; MAI stash/reset; una sessione viva per scope.

### R1 [Wave 1, explorer, READ-ONLY]: ricerca miglioramenti parte AI
- Analizza ai_client.py, ai_tab.py, suggest_worker.py, organizer.py, musicbrainz_client.py + UX corrente; propone miglioramenti ORDINATI con evidenza (prompt, output strutturati, streaming, caching, batching, gestione errori, arricchimento contesto MB). NIENTE codice.

### T22 [Wave 1, fixer]: estrazione residua fixer_tab (<600 righe)
- Da fixer_tab.py (802): estrae dialog fallimenti → ui/fixer_dialogs.py; metodi DB (load_from_scan, _load_saved_files, _load_file_entry, _reset_database, _update_db_after_fix) → fixer_repository.py (o scan_cache repo). Superficie pubblica invariata; test solo repath patch-target. Cancelli: fixer_tab <600, suite 933+, coverage (Miss=0 / ≥95%), ruff, launch, diff stat come evidenza.

### T23 [Wave 1, fixer]: undo journal per tag write (+ CLI undo)
- Nuovo musichouse/undo.py: journal JSONL append-only in config dir (path, artist/title PRIMA della scrittura, timestamp); tag_writer.write_tags lo alimenta prima di scrivere; nuovo sottocommando `musichouse undo [--list] [--restore PATH|latest]` in cli.py. Test con mp3 reali. File: undo.py (nuovo), tag_writer.py, cli.py, test.

### T24 [Wave 2, fixer, dopo T22]: migrazione QAbstractTableModel (opzione B)
- FixerTable passa da QTableWidget+rebuild a QAbstractTableModel+QTableView virtualizzato; comportamento invariato (checkbox, drag-fill, edit, filtro, ordinamento per cartella, NoSelection). Bench: rebuild 12k da 0,29s → target <0,05s. La più rischiosa: checkpoint dedicato prima.

### T25 [Wave 3, fixer, dopo T24]: UX di flusso + dry-run
- Filtro per cartella (dropdown o grouping) + modalità "correggi e passa" (revisione un-file-alla-volta) + anteprima dry-run prima di Auto-Fix All (dialog con modifiche pianificate, conferma). Include pulsante Undo nell'UI che usa T23.

### T26 [Wave 1, fixer]: keep-best-copy nel dedupe
- duplicates.py/duplicates_tab.py: la copia di riferimento non è "la prima" ma la migliore per bitrate (eyed3), tie-break durata/percorso. Test con bitrate differenziati.

### T27 [Wave 2, fixer]: export piano organize (CSV/HTML)
- organize_tab.py/organizer.py: esporta il piano (move/rename suggeriti) in CSV o HTML dalla tab.

### T28 [Wave 4, ULTIMA]: i18n Qt-nativa
- tr() wrapping + file .ts/.qm + switch lingua IT/EN in Settings. Solo dopo che tutte le UI sono stabilizzate.

## T21 ✅ COMPLETE 2026-12-02: performance fixer a 12k righe + contatore

- **Bench prima→dopo (12k, offscreen)**: `_select_and_scroll_to_file` 10,48s→0,027s (~400×); `_mark_failed_row` ~10s-class→0,023s; `apply_filter` 0,48→0,29s (rebuild bloccato con blockSignals+setUpdatesEnabled, save/restore per compat `_apply_fill`). Lookup O(righe) via UserRole data-index, match per path esatto (più stretto del vecchio match filename — documentato).
- **UX**: contatore "X of Y" accanto al filtro (aggiornato su filtro, ricerca e add_file_entry).
- **Extra scoperto e fissato**: `./main.py` dipendeva dal python ambientale — con un PATH che punta al venv di un altro progetto partiva con ModuleNotFoundError PyQt6. Lo shim ora ri-esegue nel `.venv` di progetto quando serve (os.execv). Verificato: 124 con PATH inquinato, `--version` funziona.
- **Verify**: 933 passati, ruff pulito, launch 124 (via venv e via shim auto-curativo).
- **Parked**: migrazione QAbstractTableModel (opzione B) solo se 0,29s/rebuild dovesse dare fastidio; UX di flusso C (filtro per cartella / modalità revisione) su richiesta.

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
