#!/usr/bin/env python3
"""Build the French guide page from the committed translation catalogue."""
from __future__ import annotations
import argparse, json
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]
from bs4 import BeautifulSoup
ROOT = _repo_root(1)
GUIDE=ROOT / "development" / "code" / "docs"/"user-guide"
SRC=GUIDE/"index.html"; MAP=GUIDE/"fr.json"; OUT=GUIDE/"index.fr.html"

def build() -> str:
    soup=BeautifulSoup(SRC.read_text(encoding="utf-8"),"html.parser")
    mapping=json.loads(MAP.read_text(encoding="utf-8"))
    for node in list(soup.find_all(string=True)):
        if not node.strip() or node.parent.name in ("script","style","svg"):
            continue
        value=str(node)
        if value in mapping:
            node.replace_with(mapping[value])
    soup.html["lang"]="fr"
    if soup.title:
        soup.title.string="Guide utilisateur — PeerForge Adverge Research"
    head=soup.head
    for href,lang in (("index.html","en"),("index.fr.html","fr")):
        link=soup.new_tag("link",rel="alternate",hreflang=lang,href=href)
        head.append(link)
    hero=soup.find("header",class_="hero")
    if hero:
        p=soup.new_tag("p",attrs={"class":"meta"})
        a=soup.new_tag("a",href="index.html",hreflang="en")
        a.string="English"
        p.append(a)
        hero.append(p)
    return str(soup)

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("--check",action="store_true"); args=ap.parse_args(argv)
    expected=build()
    if args.check:
        if not OUT.is_file() or OUT.read_text(encoding="utf-8")!=expected:
            print("FAIL drifted French guide: %s" % OUT.relative_to(ROOT)); return 1
        return 0
    OUT.write_text(expected,encoding="utf-8"); print("wrote %s" % OUT.relative_to(ROOT)); return 0
if __name__=="__main__": raise SystemExit(main())
