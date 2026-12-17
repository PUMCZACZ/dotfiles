# Spec Flow — instalacja i użycie

Spec Flow jest instalowany globalnie w **`~/.agents/skills/`** (Antigravity / Pi / Codex) oraz **`~/.claude/skills/` + `~/.claude/commands/`** (Claude Code): główny skill `spec-flow` oraz 11 skilli komend `/spec*`.

Nowa wersja działa **lokalnie w repozytorium** (`.spec-flow/` wykluczony przez `.git/info/exclude`), bez Obsidiana i bez zaśmiecania Gita.

## Najważniejsze założenia

- **Lokalny folder `.spec-flow/` w repozytorium:** trzyma `config.json`, `board.md`, tickety (`spec.md`, `summary.md`, `brief.json`, `brief.html`, notatki). Do Gita trafiają tylko kod, testy oraz ewentualne ADR-y w `docs/ADR/`.
- **Konfiguracja per repozytorium (`.spec-flow/config.json`):** osobne komendy testów/lintera, domyślne `level` / `rigor` / `buildMode`, `autoCommit` / `autoPush` oraz ewentualne `modelsOverride`.
- **Reguły jako pliki ze scope (`.spec-flow/rules/<id>.md`):** ticket przypina do `## Rules` w `spec.md` tylko reguły pasujące do plików, które rusza. Reguła może mieć `check:` (komenda albo `ast-grep` z `<id>.yml`), który `rules_check` odpala przy każdym kroku, w QA i przy zamknięciu. Szczegóły: `references/rules.md`.
- **Mapa funkcji (`.spec-flow/feature-map.md`):** co widzi użytkownik i gdzie to jest w kodzie; trasy i ekrany generuje `feature_map_sync` (ast-grep). Researcher zaczyna od niej. Szczegóły: `references/feature-map.md`.
- **Goal Anchor (Kotwica celu) + wizualny `brief.html`:** przed kodowaniem agent pisze tylko `brief.json` (krótkie pola + diagramy Mermaid), a `render_brief` składa z niego `brief.html` według szablonu `brief/` (`index.html`, `brief.css`, `brief.js`; nadpisywalne per repo w `.spec-flow/brief/`) i ostrzega, gdy tekstu jest za dużo. `brief_wait` serwuje brief lokalnie: przycisk **Wyślij do agenta** zapisuje `answers.md` i budzi czekającą sesję (Claude Code: zadanie w tle; Antigravity/Codex: długo działająca komenda; agenci w terminalu: `--push` przez Rex/tmux). Kopiowanie odpowiedzi zostaje jako awaryjna droga.
- **Provider-agnostic routing modeli (`references/models.json`):** szybkie modele (`flash` / `haiku`) robią research, HTML brief, QA i post-mortem; mocniejsze (`inherit`/`pro` albo `sonnet`/`opus`) robią architekturę, kod i review.
- **Suwak rygoru + zasada osiągalności (`pragmatic` domyślnie):** krytyk nie może zgłaszać edge case'ów bez wykazania realnej ścieżki wywołania od wejścia (HTTP / walidacja / kolejka).
- **Silnik przejść `specflow` (Go):** ticket zmienia aktora tylko przez `advance <stan>`. Binarka czyta workflow (wbudowany albo `.spec-flow/workflow.yaml`), sprawdza pliki, git i telemetrię testów i przepuszcza ruch tylko wtedy, gdy wszystkie warunki są spełnione. Odmowa wypisuje każdy niespełniony warunek z komendą naprawy (`Fix:`), a udany ruch wypisuje instrukcję dla kolejnego kroku. Bramka QA jest mierzona: ostatnie `run_tests verify` musi być na aktualnym drzewie, a każde kryterium `AC1…` z **Gotowe** musi mieć podpięty zielony test (`prove`). Twoją zgodę agent zapisuje Twoimi słowami (`approve T1 "…"`). Szczegóły: `references/workflow.md`.
- **Domyślny tryb budowania `step-by-step`:** developer robi 1 mały krok (1–2 klasy + test) i zatrzymuje się na Twój przegląd kodu; `autopilot` uruchamiasz jawnie flagą lub w `config.json`.

## Instalacja i aktualizacja przez Nixa

```bash
cd ~/Projects/dotfiles
./scripts/install-spec-flow.sh
```

Skrypt buduje pakiet `#spec-flow` (uruchamiając przy tym testy w Bashu i Zsh oraz walidację `models.json`) i podmienia symlinki w `~/.agents/skills/` oraz `~/.claude/`.

## Szybki start w repozytorium

1. Opcjonalnie zainicjalizuj konfigurację raz na repo:
   ```text
   /spec-board init
   ```
2. Rozpocznij zadanie:
   ```text
   /spec "Dodaj retry dla webhooków"
   ```
   lub z jawnymi flagami:
   ```text
   /spec "Dodaj retry dla webhooków" medium pragmatic step-by-step
   /spec fix "Napraw błąd 500 przy pustym payloadzie"
   /spec CP-1 autopilot
   ```

## Weryfikacja

```bash
bash "$HOME/.agents/skills/spec-flow/scripts/flow.test.sh"
zsh "$HOME/.agents/skills/spec-flow/scripts/flow.test.sh"
python3 -m json.tool "$HOME/.agents/skills/spec-flow/references/models.json" >/dev/null
```
