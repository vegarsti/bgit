# bgit

A fast, drop-in Git implementation written in [Blood](https://github.com/anomalyco/blood). It handles 30 common Git commands natively and transparently delegates any unsupported command or flag to system `git` with inherited stdio and exact exit codes.

## Benchmarks

Medians on Apple Silicon (macOS, `BGIT_NO_FALLBACK=1`) against Homebrew C `git 2.55.0`, tested on [Ghostty](https://github.com/ghostty-org/ghostty) (5,879 tracked files, 17,695 commits) and `fx` (814 files, 1,339 commits, 33 MB packfile):

| Command | Repo | `git` | `bgit` | Speedup |
|---|---|---:|---:|---:|
| `status -sb` (with `fsmonitor`) | `ghostty` | 18.9 ms | **4.4 ms** | **4.3×** |
| `status -sb` (no daemon) | `ghostty` | 24.0 ms | **12.5 ms** | **1.9×** |
| `diff` (clean worktree) | `ghostty` | 12.0 ms | **8.0 ms** | **1.5×** |
| `diff --cached` | `ghostty` | 8.1 ms | **5.0 ms** | **1.6×** |
| `diff HEAD~5..HEAD` | `ghostty` | 9.9 ms | **6.7 ms** | **1.5×** |
| `log --graph --oneline --decorate -n 12` | `ghostty` | 119.7 ms | **4.1 ms** | **29.2×** |
| `log --oneline -n 500` | `ghostty` | 9.9 ms | **5.8 ms** | **1.7×** |
| `show HEAD` | `ghostty` | 7.6 ms | **3.5 ms** | **2.1×** |
| `rev-list -n 500 HEAD` | `ghostty` | 11.3 ms | **7.5 ms** | **1.5×** |
| `grep -n "pub fn"` | `ghostty` | 64.6 ms | **55.4 ms** | **1.2×** |
| `blame -L 1,30 README.md` | `ghostty` | 75.4 ms | **70.6 ms** | **1.1×** |
| `commit -m "..."` | `ghostty` | 23.0 ms | **9.6 ms** | **2.4×** |
| `switch` roundtrip (2 branches, 5 commits apart) | `ghostty` | 51.6 ms | **29.0 ms** | **1.8×** |
| `3-way merge` | `ghostty` | 47.9 ms | **16.6 ms** | **2.9×** |
| `rebase` (2 commits) | `ghostty` | 57.2 ms | **37.9 ms** | **1.5×** |
| `stash push + pop` | `ghostty` | 111.0 ms | **52.0 ms** | **2.1×** |
| `fetch origin main` (incremental) | `fx` | 52.1 ms | **25.3 ms** | **2.1×** |
| `push origin HEAD` (incremental) | `fx` | 62.3 ms | **56.7 ms** | **1.1×** |
| Fallback to system `git` | `ghostty` | 103.1 ms | 105.4 ms | +2.3 ms |

## What's Native

- **Inspect & search:** `status` (`-s`, `-b`, `-sb`, `--porcelain`, `--porcelain=v2`, conflict states), `diff` (`-M`/`--no-renames`, `--cached`, `--stat`, `--name-only`, `--name-status`, pathspecs), `log` (`--oneline`, `--graph`, `--decorate`, `--stat`, `--no-merges`, `A..B`), `show` (`-m`, `-M`, `<rev>:<path>`), `rev-parse`, `rev-list` (`--count`, `--first-parent`, `--reverse`, `--parents`, `--left-right`, `A..B`, `A...B`), `grep` (parallel SIMD regex via Blood's `regex`), `blame` (`-L`, `--porcelain`), `cat-file`.
- **Local writes & navigation:** `init`, `add`, `rm`, `commit` (`-a`, `--amend`, `--no-edit`, `--trailer`, hooks `pre-commit`/`commit-msg`/`post-commit`), `switch`, `checkout`, `restore`, `reset` (`--soft`/`--mixed`/`--hard`/pathspecs), `branch`, `tag` (lightweight & annotated).
- **Merging & history:** `merge`, `cherry-pick`, `rebase` (including auto-dropping empty/already-landed commits), `stash` (native `refs/stash` + `logs/refs/stash` format), with rename-aware 3-way text merging via Blood's `diff.merge_lines_3way`.
- **Remotes & wire protocol:** `remote`, `ls-remote`, `fetch`, `pull`, `push`, `clone` — native `pkt-line`, `side-band-64k`, `.pack` v2 builder, and `.idx` v2 indexer (`OFS_DELTA`, `REF_DELTA`, thin-pack completion, hardware CRC-32) over local pipes, single-connection SSH, and Smart HTTP(S) (`curl`), honoring `url.<base>.insteadOf`.
- **Ergonomics & extras:** native expansion of simple `[alias]` entries from `~/.gitconfig`, auto-TTY colors + terminal-height-aware `less -FRX` paging, an optional macOS FSEvents `fsmonitor` daemon (`bgit fsmonitor start|stop|status`), and fallback telemetry (`bgit --fallback-stats`).

## Why It's Fast

- **Low startup overhead** (~3 ms vs ~6 ms for `git`) in a single ~2 MB arm64 binary with no internal helper subprocesses.
- **Zero-copy `mmap`** for `.git/index`, `.idx` v2, and `.pack` files, plus a 256-entry delta-base cache.
- **Subtree-skipping & bounded graph walks:** `.git/index` `TREE` cache in `status`/`diff --cached`, recursive tree-OID pruning in `diff`/`show`/`checkout`, and bidirectional `paint_down_to_common` for merge-bases and ahead/behind counts.
- **Parallelism:** concurrent tracked-file `lstat` + 2-level work-stealing untracked directory walk, parallel multi-file diff formatting, and parallel `grep`.
- **Streaming `log --graph`:** doesn't force full-history topo-sort for bounded `-n` queries (hence 29× on `ghostty`).

## Caveats & Trade-offs

Be realistic before swapping this in as your `git`:

- **Experimental / pre-alpha language:** [Blood](https://github.com/anomalyco/blood) itself is pre-alpha (`0.0.28`), and `bgit` is a young rewrite. All write paths are verified with differential tests against real `git`, `git verify-pack -v`, and `git fsck --full --strict`, and use atomic lockfiles + reflogs, but real `git` has 20 years of battle-testing.
- **Features `bgit` intentionally delegates to system `git`:**
  - `.gitattributes` clean/smudge filters (including Git LFS) — auto-detected and delegated on write commands.
  - SHA-256 repositories and `reftable` ref storage — auto-detected and delegated.
  - Network operations (`fetch`/`pull`/`push`) on shallow clones (`.git/shallow`) and authenticated HTTPS pushes — auto-delegated.
  - Interactive/advanced flags (`add -p`, `rebase -i`, `commit` with `$EDITOR`, GPG signing, `worktree`, `submodule`, `bisect`, `cherry`, `for-each-ref`, etc.) — auto-delegated.
- **Not yet optimized for 100k+ file monorepos:** `bgit` does not yet read `.git/objects/info/commit-graph` or `multi-pack-index`, and does not support sparse-checkout or submodule recursion.
- **Full local clone (`git clone /local/path`):** currently ~1.5× slower than `git` (~273 ms vs ~178 ms on `fx`) because initial worktree file writes run sequentially.
- **Transport safety:** HTTPS uses system `curl` and SSH uses system `ssh` rather than Blood's pre-alpha TLS stack.

## Build & Test

Requires [Blood](https://github.com/anomalyco/blood) `0.0.28+`:

```sh
blood check
blood test                                                # 114 unit tests (MemFs, deterministic tasks/clock/env)
BLOOD_CPU=native blood build --release --lto=thin -o bgit # native binary (~2 MB)
python3 scripts/diff_test.py                              # differential tests + git verify-pack + git fsck --full --strict
```

## Install

Side-by-side:

```sh
ln -sf "$(pwd)/bgit" ~/.local/bin/bgit
```

Or as a drop-in `git` wrapper (with `~/.local/bin` ahead of system `git` on `PATH` — `bgit` skips itself when locating fallback `git` so it never self-loops):

```sh
ln -sf "$(pwd)/bgit" ~/.local/bin/git
```

Optional FSEvents daemon per repo (drops `status` to ~4–5 ms on large repos):

```sh
git fsmonitor start
```

### Environment Variables

- `BGIT_SAFE_MODE=1` — delegate `merge`, `rebase`, `cherry-pick`, `fetch`, `pull`, `push`, and `clone` to system `git`.
- `BGIT_NO_FALLBACK=1` — disable fallback and exit non-zero if a command/flag isn't handled natively.
- `BGIT_LOG_FALLBACKS=0` — disable logging delegated commands to `~/.cache/bgit/fallbacks.log` (view with `bgit --fallback-stats`).
- `BGIT_REAL_GIT=/path/to/git` — override which system `git` binary fallback invokes.

## License

MIT
