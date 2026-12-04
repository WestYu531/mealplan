"""Freeze/install only the two reviewed support catalogs; no user plans or secrets.

The original 100k release stays separate and immutable. Both packages are for
research/education under their source terms, not an unrestricted public dataset.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.quantified import validate_catalog
from meal_agent.meal_prep_data import validate_library
FILES=['data/verified/western_catalog.json','data/verified/meal_prep_library.json']


def validate(files):
    catalog=validate_catalog(json.loads(files[FILES[0]]));validate_library(json.loads(files[FILES[1]]),catalog)


def package(root,destination):
    if destination.exists():raise ValueError('Preserve existing support package; choose a new destination.')
    files={name:(root/name).read_bytes() for name in FILES};validate(files)
    manifest={'schema_version':'mealplan-runtime-support-1','scope':'Frozen reviewed components and prep catalog, no sessions or credentials.',
        'source_terms':'Respect each recipe/nutrient source license and RecipeNLG noncommercial research/education terms for the separate 100k release.',
        'files_sha256':{name:hashlib.sha256(body).hexdigest() for name,body in files.items()}}
    files['manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode();destination.parent.mkdir(parents=True,exist_ok=True)
    with tarfile.open(destination,'w:gz') as archive:
        for name,body in files.items():
            entry=tarfile.TarInfo(name);entry.size=len(body);entry.mode=0o644;entry.mtime=0;archive.addfile(entry,io.BytesIO(body))
    return manifest


def install(root,source,verify_only=False):
    with tarfile.open(source,'r:gz') as archive:
        members=archive.getmembers()
        if {m.name for m in members}!=set(FILES+['manifest.json']) or len(members)!=3 or any(not m.isfile() or m.size>10_000_000 for m in members):raise ValueError('Unexpected support package contents.')
        files={m.name:archive.extractfile(m).read() for m in members}
    manifest=json.loads(files.pop('manifest.json'))
    if manifest.get('schema_version')!='mealplan-runtime-support-1' or set(manifest.get('files_sha256',{}))!=set(FILES):raise ValueError('Invalid support manifest.')
    for name,body in files.items():
        if hashlib.sha256(body).hexdigest()!=manifest['files_sha256'][name]:raise ValueError('Support checksum mismatch.')
        if (root/name).exists() and (root/name).read_bytes()!=body:raise ValueError('Different existing catalog retained; use a fresh project directory.')
    validate(files)
    if not verify_only:
        for name,body in files.items():
            target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
            if not target.exists():target.write_bytes(body)
    return manifest


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['package','install']);p.add_argument('--file',type=Path,required=True);p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--verify-only',action='store_true');a=p.parse_args()
    result=package(a.root,a.file) if a.action=='package' else install(a.root,a.file,a.verify_only);print(json.dumps(result,indent=2))
