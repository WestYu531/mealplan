"""Render optional Matplotlib EDA figures from a verified corpus report (no rescan)."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report_dir', type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    folder = args.report_dir.resolve()
    if (root / 'data/processed/corpus-v2').resolve() not in folder.parents:
        parser.error('Use a completed report under data/processed/corpus-v2.')
    path = folder / 'analysis.json'
    manifest = json.loads((folder / 'manifest.json').read_text())
    if sha(path) != manifest['output_sha256']['analysis.json']:
        parser.error('Analysis report differs from its manifest.')
    report = json.loads(path.read_text())
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False})
    output = folder / 'figures'
    output.mkdir(exist_ok=False)
    color = '#477262'
    outputs = []
    def save(fig, name):
        fig.tight_layout()
        for extension in ['png', 'svg']:
            target = output / (name + '.' + extension)
            fig.savefig(target, dpi=170, bbox_inches='tight')
            outputs.append(target)
        plt.close(fig)
    counts = report['cleaning']['counts']
    fig, ax = plt.subplots(figsize=(9, 4))
    labels = ['Raw source', 'Retained retrieval', 'Lunch candidates']
    values = [counts[k] for k in ['source_rows_scanned', 'clean_recipes', 'lunch_candidates']]
    bars = ax.barh(labels[::-1], values[::-1], color=color)
    ax.bar_label(bars, labels=[f'{v:,}' for v in values[::-1]], padding=5)
    ax.set_xlim(0, max(values) * 1.2)
    ax.set_xlabel('Recipe records (nested populations; do not add)')
    ax.set_title('Corpus populations after exact-rule cleaning')
    save(fig, '01-populations')
    raw = report['raw']['missing_by_field']
    rows = sorted(raw.items(), key=lambda x: x[1]['percent'], reverse=True)[:12]
    fig, ax = plt.subplots(figsize=(10, 5))
    bars = ax.barh([k for k, _ in rows][::-1], [v['percent'] for _, v in rows][::-1], color=color)
    ax.bar_label(bars, fmt='%.2f%%', padding=3, fontsize=8)
    ax.set_xlim(0, 115)
    ax.set_xlabel(f"Missing percentage of all {report['raw']['rows']:,} source records")
    ax.set_title('Raw field missingness (top 12; zero is observed)')
    save(fig, '02-missingness')
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    for ax, key in zip(axes, ['ingredient_count', 'step_count', 'total_minutes']):
        rows = report['analysis']['distributions'][key]['histogram']
        labels = [r['lower_inclusive'] + '–' + r['upper_exclusive'] for r in rows]
        ax.bar(labels, [r['count'] for r in rows], color=color)
        ax.tick_params(axis='x', rotation=65)
        ax.set_title(key.replace('_', ' '))
        ax.set_ylabel('Retained records with finite value')
        ax.set_xlabel('Minutes [lower, upper)' if key == 'total_minutes' else 'Count bins [lower, upper)')
    fig.suptitle('Observed distributions (unknown values excluded)', fontsize=13)
    save(fig, '03-distributions')
    rows = report['analysis']['top_categories'][:15]
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.barh([r[0] for r in rows][::-1], [r[1] for r in rows][::-1], color=color)
    ax.set_xlabel('Retained records')
    ax.set_title('Most frequent source categories (not cuisine or accuracy labels)')
    save(fig, '04-categories')
    features = report['policy']['features']
    matrix = np.eye(len(features))
    for row in report['analysis']['feature_correlations']:
        i, j = features.index(row['left']), features.index(row['right'])
        matrix[i, j] = matrix[j, i] = row['pearson_r'] if row['pearson_r'] is not None else np.nan
    fig, ax = plt.subplots(figsize=(9, 7))
    im = ax.imshow(matrix, vmin=-1, vmax=1, cmap='RdBu_r')
    ax.set_xticks(range(len(features)), labels=features, rotation=45, ha='right')
    ax.set_yticks(range(len(features)), labels=features)
    for i in range(len(features)):
        for j in range(len(features)):
            ax.text(j, i, 'NA' if np.isnan(matrix[i, j]) else f'{matrix[i,j]:.2f}', ha='center', va='center', fontsize=9)
    fig.colorbar(im, ax=ax, label='Pearson r; pairwise n in analysis.json')
    ax.set_title('Descriptive feature correlation; outlier-sensitive, not causal')
    save(fig, '05-correlations')
    (output / 'manifest.json').write_text(json.dumps({'analysis_sha256': sha(path), 'matplotlib': matplotlib.__version__,
        'script_sha256': sha(__file__), 'figures': {p.name: sha(p) for p in outputs}}, indent=2) + '\n')
    print(json.dumps({'figures': str(output), 'files': len(outputs)}))


if __name__ == '__main__':
    main()
