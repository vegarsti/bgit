# bgit

A fast Git implementation written in [Blood](https://github.com/anomalyco/blood), with zero-copy `mmap` packfile/index reading, parallel working-tree scanning, native `[alias]` expansion, and transparent fallback to system `git` for any unsupported command or flag.

## Features

- **Faster than `git` on daily commands** (1.4x–2.9x faster across `status`, `diff`, `log`, `show`, `commit`, `switch`, `merge`, `rebase`, `stash`, and up to 29x faster on bounded `log --graph` via streaming walks).
- **26 native commands across 4 phases:**
  - **Read-only:** `status` (`-s`, `-b`, `-sb`, `--porcelain`, `--porcelain=v2`, unmerged conflict codes `UU`/`AA`/`DU`/`UD`), `diff` (`--cached`, `--stat`, `--name-only`, `--name-status`, pathspecs, hunk context headers), `log` (`-n`, `--oneline`, `--graph`, `--decorate`, `--stat`, `--no-merges`, `A..B`), `show` (`<rev>`, `<rev>:<path>`), `rev-parse` (`--short`, `--abbrev-ref`, `--verify`, `-q`, `--is-inside-work-tree`, `--show-toplevel`, `--git-dir`, `@{u}`), `cat-file`.
  - **Phase 1 (Write primitives & commits):** `init`, `add` (`-A`, `-u`, `-f`), `rm` (`--cached`, `-f`, `-r`), `commit` (`-m`, `-a`, `-am`, `--amend`, `--no-edit`, `--allow-empty`, `--no-verify`, `--trailer`, hooks `pre-commit`/`commit-msg`/`post-commit`).
  - **Phase 2 (Navigation & undo):** `switch` (`-c`/`-C`, `-d`, `-f`), `checkout` (`-b`/`-B`, `--detach`, `-- <paths>`), `restore` (`-S`, `-W`, `-s`), `reset` (`--soft`, `--mixed`, `--hard`, pathspecs, `ORIG_HEAD`), `branch` (list, create, `-d`/`-D`, `-m`/`-M`), `tag` (list, lightweight, annotated `-a -m`, `-f`, `-d`).
  - **Phase 3 (3-way merge engine):** `merge`, `cherry-pick`, `rebase` (including auto-dropping empty/already-landed commits), `stash` (native `refs/stash` + `logs/refs/stash` format).
  - **Phase 4 (Remotes & wire protocol):** `remote`, `ls-remote`, `fetch`, `pull`, `push`, `clone` — with native `pkt-line`, `side-band-64k`, `.pack` v2 builder, and `.idx` v2 indexer (`OFS_DELTA`, `REF_DELTA`, thin-pack completion, hardware CRC-32) over local, SSH, and Smart HTTP(S).
- **Drop-in `git` ergonomics:**
  - Native expansion of simple `[alias]` entries from `~/.gitconfig` and `.git/config`.
  - Auto-TTY ANSI colors, `(HEAD -> ...)` ref decorations, and automatic `less -FRX` paging for `show`/`diff`/`log` (plain unpaged text when piped).
  - Nanosecond `mtime_ns` + `ino` racy-git checks.
  - Auto-delegates repos using `.gitattributes` filters (e.g. Git LFS), SHA-256 object format, or `reftable` to system `git`.
  - Transparent fallback to system `git` with inherited stdio and exact exit codes (never self-loops even when installed as `git` on `PATH`).

## Safety Defaults & Environment Variables

By default, read-only commands and local write commands (`init`, `add`, `rm`, `commit`, `switch`, `checkout`, `restore`, `reset`, `branch`, `tag`, `stash`, `remote`, `ls-remote`) run natively, while `merge`, `rebase`, `cherry-pick`, `fetch`, `pull`, `push`, and `clone` delegate to system `git` until opted in:

- `BGIT_EXPERIMENTAL_WRITES=1` — enable native Phase 3 & Phase 4 (`merge`, `rebase`, `cherry-pick`, `fetch`, `pull`, `push`, `clone`).
- `BGIT_NO_FALLBACK=1` — disable fallback and fail if a command/flag isn't handled natively (also enables Phase 3 & 4).
- `BGIT_REAL_GIT=/path/to/git` — override which system `git` binary fallback invokes.

## Build & Test

Requires [Blood](https://github.com/anomalyco/blood) (`0.0.28+`):

```sh
blood check
blood test                                                    # 92 unit tests (MemFs, deterministic tasks/clock/env)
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
