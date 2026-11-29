"""Exposure gate for the daily publish (D-2026-11-29-1): what would become public if <new> were pushed over <old>?

    python tools/publish_gate.py <old_sha> <new_sha>      # exit 0 = PASS, 1 = REFUSE (reasons printed), 2 = error

Only files added, modified, renamed or copied between the two commits are examined (their content at <new>).
REFUSE when any of them
  * is larger than MAX_BYTES (or an .npz larger than MAX_NPZ_BYTES);
  * has a refused extension (office documents, decks, PDFs, raw logs and bags, photographs and video, archives,
    checkpoints and model exports);
  * lives under a refused path part (paper/, presentations/, drafts) or has "draft" in its file name — the
    2026-11-28 publish had to remove a Word draft, a deck and a paper draft by hand;
  * contains a secret pattern of tools/audit_public_history.py (private key, GitHub token, AWS key id, credential
    assignment). Its workstation-path pattern is not used: those paths are public by the user's 2026-11-28 choice.
A refused change is published only by a person (a separate, approved push).
"""
import re
import subprocess
import sys
from pathlib import PurePosixPath

MAX_BYTES = 10 * 1024 * 1024
MAX_NPZ_BYTES = 5 * 1024 * 1024
REFUSED_EXT = {'.doc', '.docx', '.ppt', '.pptx', '.key', '.xls', '.xlsx', '.hwp', '.pdf', '.ulg', '.bag', '.db3',
               '.mcap', '.jpg', '.jpeg', '.heic', '.mp4', '.mov', '.avi', '.mkv', '.zip', '.tar', '.gz', '.tgz',
               '.7z', '.pth', '.pt', '.ckpt', '.onnx', '.engine', '.pkl'}
REFUSED_PARTS = {'paper', 'presentations', 'presentation', 'drafts', 'draft'}
SECRETS = {
    'private_key_header': re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----'),
    'github_token': re.compile(rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{50,})\b'),
    'aws_access_key_id': re.compile(rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b'),
    'credential_assignment_candidate': re.compile(
        rb"(?im)^\s*(?:password|api_key|access_token|secret_key)\s*[:=]\s*['\"][^'\"\s]{12,}['\"]"),
}


def git(*args, repo='.'):
    return subprocess.run(['git', '-C', repo, *args], check=True, capture_output=True).stdout


def changed(old, new, repo='.'):
    out = git('diff', '--name-status', '-z', '--no-renames', old, new, repo=repo).split(b'\0')
    files = []
    for status, path in zip(out[0::2], out[1::2]):
        if status and status[:1] in (b'A', b'M', b'T'):
            files.append(path.decode())
    return files


def reasons_for(path, size, blob):
    p = PurePosixPath(path)
    out = []
    if size > MAX_BYTES:
        out.append(f'size {size} B > {MAX_BYTES} B')
    if p.suffix.lower() == '.npz' and size > MAX_NPZ_BYTES:
        out.append(f'.npz size {size} B > {MAX_NPZ_BYTES} B')
    if p.suffix.lower() in REFUSED_EXT:
        out.append(f'refused extension {p.suffix}')
    if any(part.lower() in REFUSED_PARTS for part in p.parts[:-1]) or 'draft' in p.name.lower():
        out.append('draft / paper / presentation path')
    for name, pattern in SECRETS.items():
        if blob is not None and pattern.search(blob):
            out.append(f'secret pattern {name}')
    return out


def gate(old, new, repo='.'):
    refused = {}
    files = changed(old, new, repo)
    for path in files:
        size = int(git('cat-file', '-s', f'{new}:{path}', repo=repo))
        blob = git('cat-file', 'blob', f'{new}:{path}', repo=repo) if size <= MAX_BYTES else None
        r = reasons_for(path, size, blob)
        if r:
            refused[path] = r
    return files, refused


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    try:
        files, refused = gate(*argv)
    except subprocess.CalledProcessError as e:
        print('ERROR:', e.stderr.decode(errors='replace').strip())
        return 2
    for path, r in sorted(refused.items()):
        print(f'REFUSE {path}: {"; ".join(r)}')
    print(f'{"REFUSE" if refused else "PASS"}: {len(files)} changed files examined, {len(refused)} refused')
    return 1 if refused else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
