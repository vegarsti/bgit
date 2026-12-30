# bgit

A fast Git implementation written in [Blood](https://github.com/anomalyco/blood), with zero-copy `mmap` packfile/index reading, parallel working-tree scanning, native `[alias]` expansion, and transparent fallback to system `git` for any unsupported command or flag.

## Features

- **Faster than `git` on daily commands** (1.4x–2.9x faster across `status`, `diff`, `log`, `show`, `commit`, `switch`, `merge`, `rebase`, `stash`, and up to 29x faster on bounded `log --graph` via streaming walks).
- **30 native commands across 4 phases:**
  - **Read-only & search:** `status` (`-s`, `-b`, `-sb`, `--porcelain`, `--porcelain=v2`, unmerged conflict codes `UU`/`AA`/`DU`/`UD`), `diff` (`-M`/`--no-renames`, `--cached`, `--stat`, `--name-only`, `--name-status`, pathspecs, hunk context headers), `log` (`-n`, `--oneline`, `--graph`, `--decorate`, `--stat`, `--no-merges`, `A..B`), `show` (`-m`, `-M`, `<rev>`, `<rev>:<path>`), `rev-parse` (`--short`, `--abbrev-ref`, `--verify`, `-q`, `--is-inside-work-tree`, `--show-toplevel`, `--git-dir`, `@{u}`), `rev-list` (`--count`, `-n`, `--first-parent`, `--reverse`, `--parents`, `--left-right`, `A..B`, `A...B`), `grep` (parallel SIMD `regex` across tracked files or `<rev>`, `-n`, `-i`, `-F`, `-w`, `-E`, `-l`, `-c`), `blame` (`-L`, `--porcelain`), `cat-file`.
  - **macOS FSEvents daemon (`fsmonitor`):** `bgit fsmonitor start | stop | status` — native macOS FSEvents watcher over a Unix domain socket that drops `status` and zsh prompts on large repos (`ghostty`, `radius`) to **~5ms** (3–4x faster than `git`).
  - **Fallback telemetry:** automatically records commands delegated to system `git` in `~/.cache/bgit/fallbacks.log` (inspect with `bgit --fallback-stats`, clear with `--fallback-stats --clear`, disable with `BGIT_LOG_FALLBACKS=0`).
  - **Phase 1 (Write primitives & commits):** `init`, `add` (`-A`, `-u`, `-f`), `rm` (`--cached`, `-f`, `-r`), `commit` (`-m`, `-a`, `-am`, `--amend`, `--no-edit`, `--allow-empty`, `--no-verify`, `--trailer`, hooks `pre-commit`/`commit-msg`/`post-commit`).
  - **Phase 2 (Navigation & undo):** `switch` (`-c`/`-C`, `-d`, `-f`), `checkout` (`-b`/`-B`, `--detach`, `-- <paths>`), `restore` (`-S`, `-W`, `-s`), `reset` (`--soft`, `--mixed`, `--hard`, pathspecs, `ORIG_HEAD`), `branch` (list, create, `-d`/`-D`, `-m`/`-M`), `tag` (list, lightweight, annotated `-a -m`, `-f`, `-d`).
  - **Phase 3 (Rename-aware 3-way merge engine):** `merge`, `cherry-pick`, `rebase` (including auto-dropping empty/already-landed commits and resolving rename/modify cleanly), `stash` (native `refs/stash` + `logs/refs/stash` format).
  - **Phase 4 (Remotes & wire protocol):** `remote`, `ls-remote`, `fetch`, `pull`, `push`, `clone` — with native `pkt-line`, `side-band-64k`, `.pack` v2 builder, and `.idx` v2 indexer (`OFS_DELTA`, `REF_DELTA`, thin-pack completion, hardware CRC-32) over local, SSH, and Smart HTTP(S).
- **Drop-in `git` ergonomics:**
  - Native expansion of simple `[alias]` entries from `~/.gitconfig` and `.git/config`.
  - Auto-TTY ANSI colors, `(HEAD -> ...)` ref decorations, and automatic `less -FRX` paging for `show`/`diff`/`log` (plain unpaged text when piped).
  - Nanosecond `mtime_ns` + `ino` racy-git checks.
  - Auto-delegates repos using `.gitattributes` filters (e.g. Git LFS), SHA-256 object format, or `reftable` to system `git`.
  - Transparent fallback to system `git` with inherited stdio and exact exit codes (never self-loops even when installed as `git` on `PATH`).

## Safety Defaults & Environment Variables

All 30 native commands across Phases 1–4 run natively by default, with automatic fallback to system `git` for repos using `.gitattributes` filters (Git LFS), SHA-256 object format, `reftable`, shallow network negotiation (`.git/shallow`), or unsupported flags/commands:

- `BGIT_SAFE_MODE=1` — delegate `merge`, `rebase`, `cherry-pick`, `fetch`, `pull`, `push`, and `clone` to system `git`.
- `BGIT_NO_FALLBACK=1` — disable fallback and fail if a command/flag isn't handled natively.
- `BGIT_LOG_FALLBACKS=0` — disable appending fallback commands to `~/.cache/bgit/fallbacks.log`.
- `BGIT_REAL_GIT=/path/to/git` — override which system `git` binary fallback invokes.

## Build & Test

Requires [Blood](https://github.com/anomalyco/blood) (`0.0.28+`):

```sh
blood check
blood test                                                    # 114 unit tests (MemFs, deterministic tasks/clock/env)
BLOOD_CPU=native blood build --release --lto=thin -o bgit     # native binary (~2 MB)
python3 scripts/diff_test.py                                  # end-to-end differential + git verify-pack + git fsck --full --strict
```

## Install

Side-by-side:

```sh
ln -sf "$(pwd)/bgit" ~/.local/bin/bgit
```

Or as a drop-in `git` wrapper (with `~/.local/bin` ahead of system `git` on `PATH`):

```sh
ln -sf "$(pwd)/bgit" ~/.local/bin/git
```

## License

MIT
