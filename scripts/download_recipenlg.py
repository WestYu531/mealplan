"""Download a fixed RecipeNLG mirror with resumable ranges and full SHA256.

The source policy explicitly distinguishes the mirror from the original archive.
No active planning data is modified. Only the Python standard library is needed.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import argparse
import hashlib
import json
from pathlib import Path
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def obtain(root=ROOT, workers=6):
    policy_path = root / 'config/recipenlg_source_policy.json'
    policy = json.loads(policy_path.read_text())
    out = root / 'data/raw/m5-data/recipenlg' / policy['revision']
    out.mkdir(parents=True, exist_ok=True)
    target = out / policy['filename']
    if target.exists():
        if target.stat().st_size != policy['expected_bytes'] or digest(target) != policy['expected_sha256']:
            raise ValueError('Existing source file does not match the pinned source. It was not overwritten.')
        print(json.dumps({'verified_existing_file': str(target), 'sha256': policy['expected_sha256']}), flush=True)
        return target
    url = f"https://huggingface.co/datasets/{policy['repository']}/resolve/{policy['revision']}/{policy['filename']}"
    chunks = out / 'download-parts'
    chunks.mkdir(exist_ok=True)
    total = policy['expected_bytes']
    size = policy['chunk_bytes']

    def fetch(start):
        end = min(start + size, total) - 1
        part = chunks / f'{start:012d}.bin'
        receipt = part.with_suffix('.json')
        expected = end - start + 1
        if part.exists() and receipt.exists() and part.stat().st_size == expected:
            saved = json.loads(receipt.read_text())
            if digest(part) == saved.get('sha256'):
                return expected
        error = None
        for attempt in range(4):
            temporary = part.with_suffix('.part')
            try:
                request = urllib.request.Request(url + '?audit_range=' + str(start), headers={'Range': f'bytes={start}-{end}'})
                with urllib.request.urlopen(request, timeout=45) as response:
                    if response.status != 206 or response.headers.get('Content-Range') != f'bytes {start}-{end}/{total}':
                        raise ValueError('Server did not honor the exact bounded range')
                    h = hashlib.sha256()
                    written = 0
                    with temporary.open('wb') as handle:
                        while block := response.read(1024 * 1024):
                            written += len(block)
                            if written > expected:
                                raise ValueError('Range response exceeds requested size')
                            h.update(block)
                            handle.write(block)
                if written != expected:
                    raise ValueError('Range response is incomplete')
                temporary.replace(part)
                receipt.write_text(json.dumps({'start': start, 'end': end, 'bytes': expected, 'sha256': h.hexdigest()}, sort_keys=True)+'\n')
                return expected
            except Exception as exc:
                error = exc
                if attempt != 3:
                    time.sleep(min(2 ** attempt, 4))
        raise RuntimeError(f'Download range {start}-{end} failed: {error}')

    completed = 0
    starts = list(range(0, total, size))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        tasks = [pool.submit(fetch, start) for start in starts]
        for i, future in enumerate(as_completed(tasks), 1):
            completed += future.result()
            state = {'completed_ranges': i, 'total_ranges': len(starts), 'completed_bytes': completed, 'total_bytes': total}
            (out / 'download-progress.json').write_text(json.dumps(state, sort_keys=True)+'\n')
            print(json.dumps(state), flush=True)
    temporary = target.with_suffix('.assembling')
    h = hashlib.sha256()
    with temporary.open('wb') as handle:
        for start in starts:
            with (chunks / f'{start:012d}.bin').open('rb') as stream:
                for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
                    handle.write(block)
                    h.update(block)
    if temporary.stat().st_size != total or h.hexdigest() != policy['expected_sha256']:
        raise ValueError('Assembled file checksum failed; parts kept for inspection')
    temporary.replace(target)
    source = {**policy, 'download_url': url, 'verified_sha256': h.hexdigest(), 'verified_bytes': total,
              'download_script_sha256': digest(Path(__file__)), 'policy_sha256': digest(policy_path)}
    (out / 'source.json').write_text(json.dumps(source, indent=2)+'\n')
    # Delete only this downloader's verified staging files after full-file verification.
    for start in starts:
        part = chunks / f'{start:012d}.bin'
        part.unlink()
        part.with_suffix('.json').unlink()
    chunks.rmdir()
    print(json.dumps({'verified_file': str(target), 'bytes': total, 'sha256': h.hexdigest()}), flush=True)
    return target


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, choices=range(1, 9), default=6)
    args = parser.parse_args()
    obtain(workers=args.workers)
