#!/usr/bin/env python3
"""Delete untracked, single-link result files listed in a sha256 manifest (plan: PLAN.md, r1).

r1 (after independent review PASS_WITH_CHANGES): the manifest holds only deletable files (keep dirs and top-level
files removed), any refusal ABORTS before further deletion, the log is flushed+fsynced per line, the resolved path
must equal the literal path under <root>/results (no symlinked parent), and files tracked in the index OR in HEAD are
protected. Resumable: paths already logged as DELETED are skipped.
"""
import argparse, gzip, hashlib, os, subprocess, sys


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_list(args):
    out = subprocess.run(["git"] + args, capture_output=True, check=True).stdout.decode()
    return set(out.split("\0"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--keep", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--execute", action="store_true")
    a = ap.parse_args()
    a.manifest, a.keep, a.log = (os.path.abspath(x) for x in (a.manifest, a.keep, a.log))
    os.chdir(a.root)
    res_root = os.path.realpath("results")
    keep = {l.strip() for l in open(a.keep) if l.strip()}
    tracked = git_list(["ls-files", "-z", "results"]) | git_list(["ls-tree", "-r", "-z", "--name-only", "HEAD", "results"])
    done = set()
    if os.path.exists(a.log):
        done = {l.rstrip("\n").split("\t", 1)[1] for l in open(a.log) if l.startswith("DELETED\t")}
    deleted, freed = 0, 0
    with gzip.open(a.manifest, "rt") as g, open(a.log, "a") as log:
        def w(s):
            log.write(s); log.flush(); os.fsync(log.fileno())
        next(g)
        for line in g:
            h, size, _mtime, p = line.rstrip("\n").split("\t", 3)
            if p in done:
                continue
            parts = p.split("/")
            why = None
            if parts[0] != "results" or len(parts) < 3:
                why = "outside results/ or top-level file"
            elif parts[1] in keep:
                why = "keep dir"
            elif p in tracked:
                why = "tracked"
            elif not os.path.lexists(p):
                why = "missing"
            elif os.path.islink(p) or not os.path.isfile(p):
                why = "not a regular file"
            elif os.path.realpath(p) != os.path.join(res_root, *parts[1:]):
                why = "resolved path differs (symlinked parent)"
            elif os.lstat(p).st_nlink != 1:
                why = "hard-linked"
            elif sha256(p) != h:
                why = "sha256 differs from manifest"
            if why:
                w(f"REFUSED\t{p}\t{why}\n")
                print(f"ABORT: refused {p}: {why}; deleted so far {deleted} files, {freed / 1e9:.3f} GB")
                return 2
            if a.execute:
                os.unlink(p)
                w(f"DELETED\t{p}\n")
            deleted += 1
            freed += int(size)
    print(f"{'deleted' if a.execute else 'would delete'} {deleted} files, {freed / 1e9:.3f} GB; refused 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
