# bgit

A fast, drop-in Git implementation written in [Blood](https://blood-lang.org). It handles 39 common Git commands natively and transparently delegates any unsupported command or flag to system `git` with inherited stdio and exact exit codes.

## Benchmarks

Medians on Apple Silicon (macOS, `BGIT_NO_FALLBACK=1`, ThinLTO + PGO binary) against Homebrew C `git 2.55.0`, tested on [earendil-works/pi](https://github.com/earendil-works/pi) (9,308 tracked files, 16,247 commits, 178 MB across 4 packfiles, 1.0 MB `.git/index`; write/remote tests run on local clones):

| Command | `git` | `bgit` | Speedup |
|---|---:|---:|---:|
| `status -sb` (zero-parse auto `fsmonitor`) | 33.9 ms | **3.3 ms** | **10.3×** |
| `status -sb` (daemonless `getattrlistbulk`) | 34.6 ms | **16.2 ms** | **2.1×** |
| `rev-parse HEAD` | 7.7 ms | **2.7 ms** | **2.8×** |
| `diff` (clean worktree) | 16.6 ms | **10.2 ms** | **1.6×** |
| `diff --cached` | 9.5 ms | **3.5 ms** | **2.7×** |
| `diff HEAD~5..HEAD --stat` | 10.7 ms | **4.1 ms** | **2.6×** |
| `diff HEAD~200..HEAD` (parallel pack diff) | 528.5 ms | **91.7 ms** | **5.8×** |
| `diff -M --stat HEAD~500..HEAD` | 512.2 ms | **76.0 ms** | **6.7×** |
| `show HEAD` | 10.3 ms | **3.9 ms** | **2.7×** |
| `show --stat HEAD` | 10.1 ms | **3.8 ms** | **2.7×** |
| `log --graph --oneline --decorate -n 15` | 13.0 ms | **5.5 ms** | **2.4×** |
| `log --oneline -n 5000` (`commit-graph` + parallel pack) | 47.0 ms | **10.8 ms** | **4.4×** |
| `log --oneline --no-merges -n 500` | 14.4 ms | **5.1 ms** | **2.8×** |
| `shortlog -sn HEAD` (16,247 commits) | 87.9 ms | **15.1 ms** | **5.8×** |
| `reflog -n 20` | 8.7 ms | **2.7 ms** | **3.2×** |
| `describe --tags --always` | 10.4 ms | **3.3 ms** | **3.1×** |
| `rev-list --count HEAD` (16,247 commits) | 11.6 ms | **4.5 ms** | **2.6×** |
| `blame -L 1,120 README.md` (`commit-graph` + `MIDX`) | 43.3 ms | **20.5 ms** | **2.1×** |
| `worktree list --porcelain` | 8.7 ms | **4.1 ms** | **2.1×** |
| `grep "export async function"` (`fsmonitor` pack-backed) | 92.0 ms | **32.8 ms** | **2.8×** |
| `grep "export async function" HEAD` (parallel pack) | 89.0 ms | **35.5 ms** | **2.5×** |
| `add <file>` (`core.fsyncMethod=batch`) | 16.0 ms | **9.1 ms** | **1.8×** |
| `mv` roundtrip (9,308-file index) | 21.9 ms | **13.9 ms** | **1.6×** |
| `clean -fd` (20 untracked files) | 35.3 ms | **32.5 ms** | **1.1×** |
| `commit -m "..."` (`.Ordered` fsync) | 37.0 ms | **15.8 ms** | **2.3×** |
| `switch` roundtrip (2 branches, 5 commits apart) | 56.1 ms | **24.7 ms** | **2.3×** |
| `3-way merge` | 61.2 ms | **13.2 ms** | **4.6×** |
| `rebase` (2 commits) | 67.9 ms | **26.1 ms** | **2.6×** |
| `revert --no-edit HEAD` | 25.4 ms | **10.6 ms** | **2.4×** |
| `bisect start + run (16 commits) + reset` | 182.6 ms | **59.4 ms** | **3.1×** |
| `stash push + pop` | 167.6 ms | **62.4 ms** | **2.7×** |
| `gc` (30 loose commits → pack + `packed-refs`) | 92.0 ms | **32.6 ms** | **2.8×** |
| `gc --auto` (below threshold) | 7.9 ms | **2.7 ms** | **3.0×** |
| `push` (incremental) | 78.4 ms | **65.2 ms** | **1.2×** |
| `worktree add + list + remove` (9,308 files) | **1840.1 ms** | 1959.4 ms | 0.9× |
| `clone /local/path` (APFS `clonefile`, 9,308-file checkout) | **914.6 ms** | 973.5 ms | 0.9× |
| `fetch origin main` (incremental) | **67.0 ms** | 72.8 ms | 0.9× |

## What's Native

- **Inspect & search:** `status` (`-s`, `-b`, `-sb`, `--porcelain`, `--porcelain=v2`, conflict states), `diff` (`-M`/`--no-renames`, `--cached`, `--stat`, `--name-only`, `--name-status`, pathspecs), `log` (`--oneline`, `--graph`, `--decorate`, `--stat`, `--no-merges`, `A..B`), `shortlog` (`-s`, `-n`, `-e`, `-c`, `--all`, `--no-merges`), `reflog` (`show`, `exists`, `delete`), `describe` (`--tags`, `--all`, `--long`, `--always`, `--dirty`, `--match`, `--abbrev`, `--exact-match`), `show` (`-m`, `-M`, `<rev>:<path>`), `rev-parse`, `rev-list` (`--count`, `--first-parent`, `--reverse`, `--parents`, `--left-right`, `A..B`, `A...B`), `grep` (parallel SIMD regex via Blood's `regex`), `blame` (`-L`, `--porcelain`), `cat-file`, `version`.
- **Local writes & navigation:** `init`, `add`, `rm`, `mv` (`-f`, `-n`, `-k`, including directory moves), `clean` (`-f`/`-ff`, `-n`, `-d`, `-x`, `-X`, `-q`, `clean.requireForce`), `commit` (`-a`, `--amend`, `--no-edit`, `--trailer`, hooks `pre-commit`/`commit-msg`/`post-commit`), `switch`, `checkout`, `restore`, `reset` (`--soft`/`--mixed`/`--hard`/pathspecs), `branch`, `tag` (lightweight & annotated), `worktree` (`list [--porcelain]`, `add`, `remove`, `prune`, `lock`, `unlock`), `gc` (`--auto`, `--prune=now`).
- **Merging, history & debugging:** `merge`, `cherry-pick`, `revert` (`--no-commit`, `-m`, `--continue`/`--abort`/`--skip`), `rebase` (including auto-dropping empty/already-landed commits), `bisect` (`start`, `bad`, `good`, `skip`, `reset`, `log`, `run` with `CommitGraph`-accelerated midpoint search), `stash` (native `refs/stash` + `logs/refs/stash` format), with rename-aware 3-way text merging via Blood's `diff.merge_lines_3way`.
- **Remotes & wire protocol:** `remote`, `ls-remote`, `fetch`, `pull`, `push`, `clone` — native `pkt-line`, `side-band-64k`, `.pack` v2 builder, and `.idx` v2 indexer (`OFS_DELTA`, `REF_DELTA`, thin-pack completion, hardware CRC-32) over local pipes, single-connection SSH, and Smart HTTP(S) (`curl`), honoring `url.<base>.insteadOf`.
- **Ergonomics & extras:** native expansion of simple `[alias]` entries from `~/.gitconfig`, auto-TTY colors + terminal-height-aware `less -FRX` paging, an auto-starting macOS FSEvents `fsmonitor` daemon (`bgit fsmonitor start|stop|status`), and fallback telemetry (`bgit --fallback-stats`).

## Why It's Fast

- **Low startup overhead** (~3 ms vs ~8 ms for Homebrew `git`) in a single ~3 MB arm64 binary linking only `/usr/lib/libSystem.B.dylib`, with no helper subprocesses for local commands.
- **Zero-copy `mmap` + `madvise` + parallel pack decompression:** `.git/index` (`MADV_SEQUENTIAL`), `multi-pack-index` (`MIDX`, single word-wide binary search across all packs with lazy `.pack` mapping and zero `.idx` opens), `.idx` v2, `.pack` (`MADV_RANDOM`, reusable `InflateScratch` + exact `size_hint`, and a 2,048-entry / 64 MiB delta-base cache), and single/split `commit-graph` files (`OIDF`/`OIDL`/`CDAT`/`EDGE`/`GDA2`/`BIDX`/`BDAT` changed-path Murmur3 Bloom filters). `log`, `diff`, and `grep` decompress and process objects across parallel read-only `mmap`ped workers sharing the OS page cache.
- **Zero-parse `fsmonitor` cache & pack-backed `grep`:** when `.git/index` and `HEAD` haven't changed and `FSEvents` reports 0 dirty paths, `status` skips parsing `.git/index` and touching packfiles completely (**3.3 ms** on 9,308 files — **10.3× faster**), and `grep` reads clean tracked files directly from `mmap`ped `.pack` across parallel workers while reading dirty files from disk (**32.8 ms**, bypassing APFS VFS vnode lock contention).
- **Subtree-skipping & bounded graph walks:** `.git/index` `TREE` cache in `status`/`diff --cached`, recursive tree-OID pruning in `diff`/`show`/`checkout`, direct `u32` `CommitGraph` walks in `rev-list`/`log`, and bidirectional `paint_down_to_common` for merge-bases and ahead/behind counts.
- **macOS / APFS native acceleration:** single-pass parallel `getattrlistbulk(2)` worktree scanning (zero per-file `lstat` syscalls), APFS `clonefile(2)` copy-on-write local object clones, and an auto-starting macOS `FSEvents` `fsmonitor` daemon (for repos with ≥ 500 tracked files, idle-exiting after 30 minutes).
- **Streaming `log --graph`:** doesn't force full-history topo-sort for bounded `-n` queries.

## Caveats & Trade-offs

Be realistic before swapping this in as your `git`:

- **Experimental / pre-alpha language:** [Blood](https://blood-lang.org) itself is pre-alpha (`0.0.28`), and `bgit` is a young rewrite. Write paths use atomic lockfiles, reflogs, `.Ordered` (`F_BARRIERFSYNC`) durability, and `core.fsyncMethod=batch` (configurable to `fsync`), verified with differential tests against real `git`, `git verify-pack -v`, `git fsck --full --strict`, and Blood's `std.sim.sim_fs_cut_sweep()` power-loss simulator — but real `git` has 20 years of battle-testing.
- **Features `bgit` intentionally delegates to system `git`:**
  - `.gitattributes` clean/smudge filters (including Git LFS) — auto-detected and delegated on write commands.
  - SHA-256 repositories and `reftable` ref storage — auto-detected and delegated.
  - Network operations (`fetch`/`pull`/`push`) on shallow clones (`.git/shallow`) and authenticated HTTPS pushes — auto-delegated.
  - Interactive/advanced flags (`add -p`, `rebase -i`, `commit` with `$EDITOR`, GPG signing, `gc --aggressive`, `submodule`, `cherry`, `for-each-ref`, etc.) — auto-delegated.
- **Sparse-checkout & submodules:** `bgit` does not yet support sparse-checkout cones or recursive submodule operations.
- **Transport safety:** HTTPS uses system `curl` and SSH uses system `ssh` rather than Blood's pre-alpha TLS stack.

## Build & Test

Requires [Blood](https://blood-lang.org) `0.0.28+`:

```sh
blood check
blood test                                                # 168 unit tests (MemFs, SimFs power-loss cut sweeps, deterministic tasks/clock/env)
BLOOD_CPU=native blood build --release --lto=thin -o bgit # native binary (~3.2 MB); benchmarks above also use --pgo=generate / --pgo=use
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
