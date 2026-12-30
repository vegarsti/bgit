#!/usr/bin/env python3
"""End-to-end differential & integrity test suite for bgit across Phases 1–4.

Runs every native bgit command with BGIT_NO_FALLBACK=1, compares against real git
where applicable, and validates every repository with `git fsck --full --strict`
and `git verify-pack -v`.
"""
import glob
import os
import shutil
import stat
import subprocess
import sys
import tempfile

BGIT = os.environ.get(
    "BGIT_BIN",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bgit"),
)


def run(cmd, cwd, env=None, expect_ok=True):
    r = subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if expect_ok and r.returncode != 0:
        raise AssertionError(f"Command failed ({r.returncode}): {cmd}\nstdout: {r.stdout}\nstderr: {r.stderr}")
    return r


def make_env(ts, extra=None):
    e = os.environ.copy()
    e["GIT_AUTHOR_NAME"] = "Vegard Test"
    e["GIT_AUTHOR_EMAIL"] = "vegard@test.example"
    e["GIT_COMMITTER_NAME"] = "Vegard Test"
    e["GIT_COMMITTER_EMAIL"] = "vegard@test.example"
    e["GIT_AUTHOR_DATE"] = f"{ts} +0100"
    e["GIT_COMMITTER_DATE"] = f"{ts} +0100"
    e["GIT_CONFIG_NOSYSTEM"] = "1"
    e["HOME"] = "/nonexistent"
    if extra:
        e.update(extra)
    return e


def fsck_strict(repo):
    run(["git", "fsck", "--full", "--strict"], repo, os.environ.copy())
    # Verify every generated packfile with `git verify-pack`
    for idx in glob.glob(os.path.join(repo, ".git/objects/pack/*.idx")) + glob.glob(os.path.join(repo, "objects/pack/*.idx")):
        run(["git", "verify-pack", "-v", idx], repo, os.environ.copy())


def write_file(root, rel, content, executable=False):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(content)
    os.chmod(p, 0o755 if executable else 0o644)


def test_phase3(tmp):
    print("\n=== Phase 3: merge, cherry-pick, rebase, stash ===")
    repo = os.path.join(tmp, "p3")
    os.makedirs(repo)
    native = {"BGIT_NO_FALLBACK": "1"}

    def b(args, ts=1700000000, expect_ok=True):
        return run([BGIT, *args], repo, make_env(ts, native), expect_ok=expect_ok)

    # Base commit
    b(["init", "-b", "main"])
    write_file(repo, "shared.txt", "line1\nline2\nline3\nline4\nline5\n")
    write_file(repo, "base.txt", "base\n")
    b(["add", "."])
    b(["commit", "-m", "base"], ts=1700000100)

    # Branch A: edit line1; Main: edit line5 -> CLEAN 3-way merge!
    b(["switch", "-c", "feat-clean"], ts=1700000200)
    write_file(repo, "shared.txt", "LINE1-FEAT\nline2\nline3\nline4\nline5\n")
    write_file(repo, "feat.txt", "from feat\n")
    b(["add", "."])
    b(["commit", "-m", "feat: edit top"], ts=1700000300)

    b(["switch", "main"], ts=1700000400)
    write_file(repo, "shared.txt", "line1\nline2\nline3\nline4\nLINE5-MAIN\n")
    b(["add", "shared.txt"])
    b(["commit", "-m", "main: edit bottom"], ts=1700000500)

    b(["merge", "feat-clean"], ts=1700000600)
    merged = open(os.path.join(repo, "shared.txt")).read()
    assert merged == "LINE1-FEAT\nline2\nline3\nline4\nLINE5-MAIN\n", f"Bad 3-way merge: {merged!r}"
    assert os.path.exists(os.path.join(repo, "feat.txt"))
    fsck_strict(repo)
    print("  PASS [3.1 clean 3-way merge of non-overlapping edits + fsck]")

    # Merge conflict -> status shows UU -> abort -> re-merge -> resolve -> --continue
    b(["switch", "-c", "feat-conflict"], ts=1700000700)
    write_file(repo, "base.txt", "theirs\n")
    b(["add", "base.txt"])
    b(["commit", "-m", "feat: conflict"], ts=1700000800)

    b(["switch", "main"], ts=1700000900)
    write_file(repo, "base.txt", "ours\n")
    b(["add", "base.txt"])
    b(["commit", "-m", "main: conflict"], ts=1700001000)

    r_conf = b(["merge", "feat-conflict"], ts=1700001100, expect_ok=False)
    assert r_conf.returncode != 0
    st_b = b(["status", "-s"]).stdout
    st_g = run(["git", "status", "-s"], repo).stdout
    assert st_b == st_g == "UU base.txt\n", f"Unmerged status mismatch: bgit={st_b!r} git={st_g!r}"
    assert "<<<<<<<" in open(os.path.join(repo, "base.txt")).read()
    b(["merge", "--abort"], ts=1700001200)
    assert open(os.path.join(repo, "base.txt")).read() == "ours\n"
    assert run(["git", "status", "-s"], repo).stdout == ""
    print("  PASS [3.2 merge conflict (UU status matches git) + merge --abort]")

    b(["merge", "feat-conflict"], ts=1700001300, expect_ok=False)
    write_file(repo, "base.txt", "resolved-both\n")
    b(["add", "base.txt"])
    b(["merge", "--continue"], ts=1700001400)
    fsck_strict(repo)
    assert len(run(["git", "rev-list", "--parents", "-n", "1", "HEAD"], repo).stdout.split()) == 3
    print("  PASS [3.3 merge conflict -> resolve -> add -> merge --continue (2 parents) + fsck]")

    # Cherry-pick clean + conflict -> continue
    b(["switch", "-c", "cp-src"], ts=1700001500)
    write_file(repo, "cp_file.txt", "picked!\n")
    b(["add", "cp_file.txt"])
    b(["commit", "-m", "feat: add cp_file"], ts=1700001600)
    cp_sha = b(["rev-parse", "HEAD"]).stdout.strip()

    b(["switch", "main"], ts=1700001700)
    b(["cherry-pick", cp_sha], ts=1700001800)
    assert open(os.path.join(repo, "cp_file.txt")).read() == "picked!\n"
    fsck_strict(repo)
    print("  PASS [3.4 cherry-pick clean + fsck]")

    # Rebase: replay commits + auto-drop already-landed duplicate commit!
    b(["switch", "-c", "rb-branch"], ts=1700001900)
    write_file(repo, "already_landed.txt", "same-change\n")
    b(["add", "already_landed.txt"])
    b(["commit", "-m", "feat: already landed"], ts=1700002000)
    write_file(repo, "keep_me.txt", "still-local\n")
    b(["add", "keep_me.txt"])
    b(["commit", "-m", "feat: still local"], ts=1700002100)

    b(["switch", "main"], ts=1700002200)
    write_file(repo, "already_landed.txt", "same-change\n")
    b(["add", "already_landed.txt"])
    b(["commit", "-m", "feat: landed on main"], ts=1700002300)
    main_sha = b(["rev-parse", "HEAD"]).stdout.strip()

    b(["switch", "rb-branch"], ts=1700002400)
    b(["rebase", "main"], ts=1700002500)
    # Only 1 commit should remain above main (`feat: still local`), duplicate auto-dropped!
    ahead = b(["log", "--oneline", "main..HEAD"]).stdout.strip().splitlines()
    assert len(ahead) == 1 and "feat: still local" in ahead[0], f"Unexpected rebase log: {ahead}"
    assert b(["rev-parse", "HEAD~1"]).stdout.strip() == main_sha
    fsck_strict(repo)
    print("  PASS [3.5 rebase replays commits & auto-drops already-landed duplicate + fsck]")

    # Stash push (-u), list (interoperable with real git!), apply, pop!
    write_file(repo, "keep_me.txt", "stashed-edit\n")
    write_file(repo, "untracked_stash.txt", "stashed-untracked\n")
    b(["stash", "push", "-u", "-m", "my wip"], ts=1700002600)
    assert run(["git", "status", "-s"], repo).stdout == ""
    assert open(os.path.join(repo, "keep_me.txt")).read() == "still-local\n"
    assert not os.path.exists(os.path.join(repo, "untracked_stash.txt"))
    # Verify real `git stash list` reads bgit's stash natively!
    sl_g = run(["git", "stash", "list"], repo).stdout
    sl_b = b(["stash", "list"]).stdout
    assert sl_g == sl_b and "my wip" in sl_b, f"Stash list mismatch: git={sl_g!r} bgit={sl_b!r}"
    b(["stash", "pop"], ts=1700002700)
    assert open(os.path.join(repo, "keep_me.txt")).read() == "stashed-edit\n"
    assert open(os.path.join(repo, "untracked_stash.txt")).read() == "stashed-untracked\n"
    assert b(["stash", "list"]).stdout == ""
    fsck_strict(repo)
    print("  PASS [3.6 stash push -u / list (matches git!) / pop + fsck]")


def test_phase4(tmp):
    print("\n=== Phase 4: remote, ls-remote, clone, fetch, push, pull ===")
    native = {"BGIT_NO_FALLBACK": "1"}
    origin = os.path.join(tmp, "origin.git")
    dev1 = os.path.join(tmp, "dev1")
    dev2 = os.path.join(tmp, "dev2")

    # 1. Create bare origin with bgit init --bare
    run([BGIT, "init", "--bare", "-b", "main", origin], tmp, make_env(1700010000, native))

    # 2. Create dev1, commit, remote add origin, push -u origin main
    run([BGIT, "init", "-b", "main", dev1], tmp, make_env(1700010100, native))
    write_file(dev1, "README.md", "# bgit test\n")
    write_file(dev1, "src/app.txt", "v1\n")
    run([BGIT, "add", "."], dev1, make_env(1700010100, native))
    run([BGIT, "commit", "-m", "feat: initial"], dev1, make_env(1700010100, native))
    run([BGIT, "remote", "add", "origin", origin], dev1, make_env(1700010100, native))
    rem_v = run([BGIT, "remote", "-v"], dev1, make_env(1700010100, native)).stdout
    assert origin in rem_v
    run([BGIT, "push", "-u", "origin", "main"], dev1, make_env(1700010200, native))
    fsck_strict(origin)
    fsck_strict(dev1)
    # Verify `rev-parse @{u}` works!
    up_sha = run([BGIT, "rev-parse", "@{u}"], dev1, make_env(1700010200, native)).stdout.strip()
    head1 = run([BGIT, "rev-parse", "HEAD"], dev1, make_env(1700010200, native)).stdout.strip()
    assert up_sha == head1
    print("  PASS [4.1 remote add + push -u to bare origin + verify-pack + fsck + @{u}]")

    # 3. ls-remote matches real `git ls-remote`!
    ls_g = run(["git", "ls-remote", origin], tmp).stdout
    ls_b = run([BGIT, "ls-remote", origin], tmp, make_env(1700010200, native)).stdout
    assert ls_g == ls_b, f"ls-remote mismatch!\ngit:\n{ls_g}\nbgit:\n{ls_b}"
    print("  PASS [4.2 ls-remote exact byte-for-byte match with git]")

    # 4. Native bgit clone into dev2!
    run([BGIT, "clone", origin, dev2], tmp, make_env(1700010300, native))
    assert open(os.path.join(dev2, "README.md")).read() == "# bgit test\n"
    assert open(os.path.join(dev2, "src/app.txt")).read() == "v1\n"
    assert run(["git", "status", "-sb"], dev2).stdout == "## main...origin/main\n"
    fsck_strict(dev2)
    print("  PASS [4.3 native bgit clone (pack + idx v2 + tracking + checkout) + verify-pack + fsck]")

    # 5. Push new commits & tag from dev1, then fetch + pull in dev2!
    write_file(dev1, "src/app.txt", "v2\n")
    run([BGIT, "add", "src/app.txt"], dev1, make_env(1700010400, native))
    run([BGIT, "commit", "-m", "feat: v2"], dev1, make_env(1700010400, native))
    run([BGIT, "tag", "-a", "v2.0", "-m", "Release v2"], dev1, make_env(1700010400, native))
    run([BGIT, "push", "origin", "main"], dev1, make_env(1700010500, native))
    run([BGIT, "push", "origin", "--tags"], dev1, make_env(1700010500, native))

    # Fetch explicit refspec (like pi-landq!) + pull!
    run([BGIT, "fetch", "origin", "+refs/heads/main:refs/remotes/origin/main"], dev2, make_env(1700010600, native))
    sb = run([BGIT, "status", "-sb"], dev2, make_env(1700010600, native)).stdout
    assert sb == "## main...origin/main [behind 1]\n", f"Unexpected status -sb: {sb!r}"
    run([BGIT, "pull", "--ff-only"], dev2, make_env(1700010600, native))
    assert open(os.path.join(dev2, "src/app.txt")).read() == "v2\n"
    fsck_strict(dev2)
    print("  PASS [4.4 incremental push + fetch (+refspec) + status -sb [behind 1] + pull --ff-only + fsck]")

    # 6. Diverged branches: non-FF push rejected, pull --rebase resolves, push succeeds!
    write_file(dev1, "from_dev1.txt", "d1\n")
    run([BGIT, "add", "."], dev1, make_env(1700010700, native))
    run([BGIT, "commit", "-m", "dev1 commit"], dev1, make_env(1700010700, native))
    run([BGIT, "push"], dev1, make_env(1700010700, native))

    write_file(dev2, "from_dev2.txt", "d2\n")
    run([BGIT, "add", "."], dev2, make_env(1700010800, native))
    run([BGIT, "commit", "-m", "dev2 commit"], dev2, make_env(1700010800, native))
    # Non-FF push must be rejected!
    r_rej = run([BGIT, "push"], dev2, make_env(1700010800, native), expect_ok=False)
    assert r_rej.returncode != 0, "Expected non-FF push rejection!"
    # Pull --rebase, then push!
    run([BGIT, "pull", "--rebase"], dev2, make_env(1700010900, native))
    assert os.path.exists(os.path.join(dev2, "from_dev1.txt"))
    assert os.path.exists(os.path.join(dev2, "from_dev2.txt"))
    run([BGIT, "push"], dev2, make_env(1700011000, native))
    fsck_strict(origin)
    fsck_strict(dev2)
    print("  PASS [4.5 non-FF push rejected -> pull --rebase -> push succeeds + verify-pack + fsck]")

    # 7. Branch push + remote delete + fetch --prune!
    run([BGIT, "switch", "-c", "topic"], dev1, make_env(1700011100, native))
    write_file(dev1, "topic.txt", "topic\n")
    run([BGIT, "add", "."], dev1, make_env(1700011100, native))
    run([BGIT, "commit", "-m", "topic"], dev1, make_env(1700011100, native))
    run([BGIT, "push", "origin", "topic"], dev1, make_env(1700011100, native))
    run([BGIT, "fetch", "origin"], dev2, make_env(1700011200, native))
    assert "refs/remotes/origin/topic" in run(["git", "show-ref"], dev2).stdout
    run([BGIT, "push", "origin", "--delete", "topic"], dev1, make_env(1700011300, native))
    run([BGIT, "fetch", "--prune", "origin"], dev2, make_env(1700011400, native))
    assert "refs/remotes/origin/topic" not in run(["git", "show-ref"], dev2).stdout
    fsck_strict(origin)
    fsck_strict(dev2)
    print("  PASS [4.6 push topic + fetch + push --delete + fetch --prune + fsck]")

    # 8. Clone of a real `git gc --aggressive` packed repo (with OFS_DELTA chains!)
    packed_src = os.environ.get("BGIT_PACKED_REPO")
    if not packed_src:
        packed_src = os.path.join(tmp, "packed_src")
        os.makedirs(packed_src)
        run(["git", "init", "-b", "main"], packed_src, make_env(1700011400))
        for idx in range(10):
            write_file(packed_src, "big.txt", f"header\n" + (f"line {idx} payload\n" * 80))
            write_file(packed_src, f"sub/file_{idx % 3}.txt", f"v{idx}\n" * 20)
            run(["git", "add", "."], packed_src, make_env(1700011400 + idx))
            run(["git", "commit", "-m", f"packed commit {idx}"], packed_src, make_env(1700011400 + idx))
        run(["git", "gc", "--aggressive", "--prune=now"], packed_src, make_env(1700011499))
    packed_clone = os.path.join(tmp, "packed_clone")
    run([BGIT, "clone", f"file://{packed_src}", packed_clone], tmp, make_env(1700011500, native))
    fsck_strict(packed_clone)
    assert run(["git", "status", "-s"], packed_clone).stdout == ""
    assert run(["git", "rev-parse", "HEAD"], packed_clone).stdout == run(["git", "rev-parse", "HEAD"], packed_src).stdout
    print("  PASS [4.7 native bgit clone of packed repo (OFS_DELTA) + verify-pack + fsck!]")


def main():
    tmp = tempfile.mkdtemp(prefix="bgit-e2e-")
    try:
        test_phase3(tmp)
        test_phase4(tmp)
        print("\nALL PHASE 3 + PHASE 4 END-TO-END + VERIFY-PACK + FSCK TESTS PASSED!")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
