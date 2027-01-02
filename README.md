# bgit

A fast, drop-in Git implementation written in [Blood](https://github.com/anomalyco/blood). It handles 30 common Git commands natively and transparently delegates any unsupported command or flag to system `git` with inherited stdio and exact exit codes.

## Benchmarks

Medians on Apple Silicon (macOS, `BGIT_NO_FALLBACK=1`) against Homebrew C `git 2.55.0`, tested on [earendil-works/pi](https://github.com/earendil-works/pi) (9,308 tracked files, 16,247 commits, 178 MB across 4 packfiles, 1.0 MB `.git/index`; write/remote tests run on local clones):

| Command | `git` | `bgit` | Speedup |
|---|---:|---:|---:|
| `status -sb` (zero-parse auto `fsmonitor`) | 38.2 ms | **3.7 ms** | **10.3×** |
| `status -sb` (daemonless `getattrlistbulk`) | 38.6 ms | **18.4 ms** | **2.1×** |
| `rev-parse HEAD` | 5.7 ms | **2.9 ms** | **2.0×** |
| `diff` (clean worktree) | 14.6 ms | **11.1 ms** | **1.3×** |
| `diff --cached` | 8.8 ms | **4.9 ms** | **1.8×** |
| `diff HEAD~5..HEAD --stat` | 9.6 ms | **4.8 ms** | **2.0×** |
| `diff HEAD~200..HEAD` (parallel pack diff) | 526.7 ms | **90.9 ms** | **5.8×** |
| `diff -M --stat HEAD~500..HEAD` | 563.7 ms | **80.6 ms** | **7.0×** |
| `show HEAD` | 7.8 ms | **3.6 ms** | **2.2×** |
| `show --stat HEAD` | 7.0 ms | **3.3 ms** | **2.1×** |
| `log --graph --oneline --decorate -n 15` | 9.9 ms | **5.1 ms** | **1.9×** |
| `log --oneline -n 5000` (`commit-graph` + parallel pack) | 49.6 ms | **10.7 ms** | **4.6×** |
| `log --oneline --no-merges -n 500` | 15.2 ms | **4.9 ms** | **3.1×** |
| `rev-list --count HEAD` (16,247 commits) | 12.6 ms | **4.4 ms** | **2.8×** |
| `blame -L 1,120 README.md` (`commit-graph` + `MIDX`) | 48.7 ms | **22.7 ms** | **2.1×** |
| `grep "export async function"` (fsmonitor pack-backed) | 94.7 ms | **31.9 ms** | **3.0×** |
| `grep "export async function" HEAD` (12-core pack) | 95.3 ms | **36.9 ms** | **2.6×** |
| `add <file>` | 11.3 ms | **9.8 ms** | **1.2×** |
| `commit -m "..."` | 27.7 ms | **10.0 ms** | **2.8×** |
| `switch` roundtrip (2 branches, 5 commits apart) | 55.1 ms | **30.6 ms** | **1.8×** |
| `3-way merge` | 59.3 ms | **17.8 ms** | **3.3×** |
| `rebase` (2 commits) | 71.0 ms | **31.7 ms** | **2.2×** |
| `stash push + pop` | 160.7 ms | **56.7 ms** | **2.8×** |
| `clone /local/path` (APFS `clonefile`, 178 MB) | 1048.6 ms | **875.1 ms** | **1.2×** |
| `push` (incremental) | 67.5 ms | **58.9 ms** | **1.2×** |
| `fetch origin main` (incremental) | **58.6 ms** | 64.2 ms | 0.9× |

## What's Native

- **Inspect & search:** `status` (`-s`, `-b`, `-sb`, `--porcelain`, `--porcelain=v2`, conflict states), `diff` (`-M`/`--no-renames`, `--cached`, `--stat`, `--name-only`, `--name-status`, pathspecs), `log` (`--oneline`, `--graph`, `--decorate`, `--stat`, `--no-merges`, `A..B`), `show` (`-m`, `-M`, `<rev>:<path>`), `rev-parse`, `rev-list` (`--count`, `--first-parent`, `--reverse`, `--parents`, `--left-right`, `A..B`, `A...B`), `grep` (parallel SIMD regex via Blood's `regex`), `blame` (`-L`, `--porcelain`), `cat-file`.
- **Local writes & navigation:** `init`, `add`, `rm`, `commit` (`-a`, `--amend`, `--no-edit`, `--trailer`, hooks `pre-commit`/`commit-msg`/`post-commit`), `switch`, `checkout`, `restore`, `reset` (`--soft`/`--mixed`/`--hard`/pathspecs), `branch`, `tag` (lightweight & annotated).
- **Merging & history:** `merge`, `cherry-pick`, `rebase` (including auto-dropping empty/already-landed commits), `stash` (native `refs/stash` + `logs/refs/stash` format), with rename-aware 3-way text merging via Blood's `diff.merge_lines_3way`.
- **Remotes & wire protocol:** `remote`, `ls-remote`, `fetch`, `pull`, `push`, `clone` — native `pkt-line`, `side-band-64k`, `.pack` v2 builder, and `.idx` v2 indexer (`OFS_DELTA`, `REF_DELTA`, thin-pack completion, hardware CRC-32) over local pipes, single-connection SSH, and Smart HTTP(S) (`curl`), honoring `url.<base>.insteadOf`.
- **Ergonomics & extras:** native expansion of simple `[alias]` entries from `~/.gitconfig`, auto-TTY colors + terminal-height-aware `less -FRX` paging, an optional macOS FSEvents `fsmonitor` daemon (`bgit fsmonitor start|stop|status`), and fallback telemetry (`bgit --fallback-stats`).

## Why It's Fast

- **Low startup overhead** (~3 ms vs ~6 ms for `git`) in a single ~2 MB arm64 binary with no internal helper subprocesses.
- **Zero-copy `mmap` + `madvise` + multi-core pack decompression:** `.git/index` (`MADV_SEQUENTIAL`), `multi-pack-index` (`MIDX`, single word-wide binary search across all packs with lazy `.pack` mapping and zero `.idx` opens), `.idx` v2, `.pack` (`MADV_RANDOM`, reusable `InflateScratch` + exact `size_hint`, and a 2,048-entry / 64 MiB delta-base cache), and single/split `commit-graph` files (`OIDF`/`OIDL`/`CDAT`/`EDGE`/`GDA2`/`BIDX`/`BDAT` changed-path Murmur3 Bloom filters). `log`, `diff`, and `grep` decompress and process objects across parallel read-only `mmap`ped workers sharing the OS page cache.
- **Zero-parse `fsmonitor` cache & pack-backed `grep`:** when `.git/index` and `HEAD` haven't changed and `FSEvents` reports 0 dirty paths, `status` skips parsing `.git/index` and touching packfiles completely (**3.7 ms** on 9,308 files — **10.3× faster**), and `grep` reads clean tracked files directly from `mmap`ped `.pack` across 12 cores while reading only dirty files from disk (**31.9 ms**, bypassing APFS VFS vnode lock contention).
- **Subtree-skipping & bounded graph walks:** `.git/index` `TREE` cache in `status`/`diff --cached`, recursive tree-OID pruning in `diff`/`show`/`checkout`, and bidirectional `paint_down_to_common` for merge-bases and ahead/behind counts.
- **macOS / APFS native acceleration:** single-pass parallel `getattrlistbulk(2)` worktree scanning (zero per-file `lstat` syscalls), APFS `clonefile(2)` copy-on-write local clones, and an auto-starting macOS `FSEvents` `fsmonitor` daemon (for repos with ≥ 500 tracked files, idle-exiting after 30 minutes) — all linking only `/usr/lib/libSystem.B.dylib`.
- **Streaming `log --graph`:** doesn't force full-history topo-sort for bounded `-n` queries (2×–29× faster depending on merge graph density).

## Caveats & Trade-offs

Be realistic before swapping this in as your `git`:

- **Experimental / pre-alpha language:** [Blood](https://github.com/anomalyco/blood) itself is pre-alpha (`0.0.28`), and `bgit` is a young rewrite. All write paths are verified with differential tests against real `git`, `git verify-pack -v`, and `git fsck --full --strict`, and use atomic lockfiles + reflogs, but real `git` has 20 years of battle-testing.
- **Features `bgit` intentionally delegates to system `git`:**
  - `.gitattributes` clean/smudge filters (including Git LFS) — auto-detected and delegated on write commands.
  - SHA-256 repositories and `reftable` ref storage — auto-detected and delegated.
  - Network operations (`fetch`/`pull`/`push`) on shallow clones (`.git/shallow`) and authenticated HTTPS pushes — auto-delegated.
  - Interactive/advanced flags (`add -p`, `rebase -i`, `commit` with `$EDITOR`, GPG signing, `worktree`, `submodule`, `bisect`, `cherry`, `for-each-ref`, etc.) — auto-delegated.
- **Sparse-checkout & submodules:** `bgit` does not yet support sparse-checkout cones or recursive submodule operations.
- **Transport safety:** HTTPS uses system `curl` and SSH uses system `ssh` rather than Blood's pre-alpha TLS stack.

## Build & Test

Requires [Blood](https://github.com/anomalyco/blood) `0.0.28+`:

```sh
blood check
blood test                                                # 126 unit tests (MemFs, SimFs power-loss cut sweeps, deterministic tasks/clock/env)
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

### Environment Variables

- `BGIT_FSMONITOR_AUTO=0` — disable auto-starting the background `fsmonitor` daemon on large repos (≥ 500 tracked files).
- `BGIT_FSMONITOR_IDLE_SECS=1800` — idle auto-shutdown timeout for `bgit fsmonitor` in seconds (`0` disables auto-shutdown).
- `BGIT_SAFE_MODE=1` — delegate `merge`, `rebase`, `cherry-pick`, `fetch`, `pull`, `push`, and `clone` to system `git`.
- `BGIT_NO_FALLBACK=1` — disable fallback and exit non-zero if a command/flag isn't handled natively.
- `BGIT_LOG_FALLBACKS=0` — disable logging delegated commands to `~/.cache/bgit/fallbacks.log` (view with `bgit --fallback-stats`).
- `BGIT_REAL_GIT=/path/to/git` — override which system `git` binary fallback invokes.

## License

MIT
