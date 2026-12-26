"""`peerforge literature` — citation auditing and dataset curation."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, List, Optional

from . import citations, datasets, store
from .schemas import SchemaError, validate_citation_audit, validate_dataset_result


def _add_commands(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="literature_command", required=True)

    check = sub.add_parser("check", help="audit a manuscript's references and attributed claims")
    check.add_argument("input", help="manuscript PDF, DOCX or Markdown/text file")
    check.add_argument("--out", default="", help="write extraction/verification/fact_check artifacts here")
    check.add_argument("--cited-pdf", dest="cited_pdfs", action="append", default=[],
                       help="local cited PDF (filename should identify ref id, DOI, author-year or title)")
    check.add_argument("--offline", action="store_true", help="skip Crossref/OpenAlex and full-text fetching")
    check.add_argument("--use-model", action="store_true", dest="use_model",
                       help="use the configured provider route as the claim-entailment judge")
    check.add_argument("--no-save", action="store_true", help="do not persist the run in the literature store")
    check.add_argument("--json", action="store_true", help="print the full JSON audit")

    curate = sub.add_parser("curate", help="curate a schema-first dataset with provenance verification")
    curate.add_argument("sources", nargs="+", help="CSV/TSV/XLSX/PDF/DOCX/text/JSON sources")
    curate.add_argument("--schema", required=True, help="schema JSON file")
    curate.add_argument("--out", default="", help="write schema/records/verification/CSV artifacts here")
    curate.add_argument("--no-forward-fill", action="store_true", help="disable grouped-table forward fill")
    curate.add_argument("--no-save", action="store_true", help="do not persist the run in the literature store")
    curate.add_argument("--json", action="store_true", help="print the full JSON curation")

    validate = sub.add_parser("validate", help="validate citation or dataset artifacts on disk")
    validate.add_argument("artifacts", help="directory containing audit or curation artifacts")
    validate.add_argument("--kind", choices=("auto", "citations", "dataset"), default="auto")

    listing = sub.add_parser("list", help="list saved citation audits or dataset curations")
    listing.add_argument("--kind", choices=("citations", "datasets"), default="citations")
    listing.add_argument("--limit", type=int, default=20)

    show = sub.add_parser("show", help="print one saved run as JSON")
    show.add_argument("id")

    sub.add_parser("status", help="counts and latest saved literature runs")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="peerforge literature")
    _add_commands(parser)
    return parser


def _load_audit_dir(root: Path) -> dict:
    data = {}
    for key, name in (("extraction", "extraction.json"), ("verification", "verification.json"),
                      ("fact_check", "fact_check.json")):
        path = root / name
        if not path.is_file():
            raise ValueError("missing artifact: %s" % name)
        data[key] = json.loads(path.read_text(encoding="utf-8"))
    return data


def main(argv: Optional[List[str]] = None, root: Optional[str] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    command = args.literature_command
    try:
        if command == "check":
            source_path = Path(args.input)
            if not source_path.is_file():
                print("error: input not found: %s" % source_path, file=sys.stderr)
                return 2
            audit = citations.run_citation_audit(
                path=source_path, cited_pdfs=[Path(p) for p in args.cited_pdfs],
                offline=bool(args.offline), use_model=bool(args.use_model))
            paths = {}
            if args.out:
                paths = citations.write_citation_artifacts(Path(args.out), audit)
            if not args.no_save:
                stored = store.save_run("citations", audit)
                audit = stored
            if args.json:
                print(json.dumps(audit, indent=2, sort_keys=True))
            else:
                print(citations.render_citation_report(audit), end="")
                if audit.get("id"):
                    print("id: %s" % audit["id"])
                for key, value in paths.items():
                    print("%s: %s" % (key, value))
            return 0
        if command == "curate":
            schema_path = Path(args.schema)
            if not schema_path.is_file():
                print("error: schema not found: %s" % schema_path, file=sys.stderr)
                return 2
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            missing = [source for source in args.sources if not Path(source).is_file()]
            if missing:
                print("error: source not found: %s" % ", ".join(missing), file=sys.stderr)
                return 2
            curation = datasets.curate_dataset(
                [Path(source) for source in args.sources], schema,
                forward_fill=not args.no_forward_fill)
            paths = {}
            if args.out:
                paths = datasets.write_dataset_artifacts(Path(args.out), curation)
            if not args.no_save:
                curation = store.save_run("datasets", curation)
            if args.json:
                print(json.dumps(curation, indent=2, sort_keys=True))
            else:
                print(datasets.render_dataset_report(curation), end="")
                if curation.get("id"):
                    print("id: %s" % curation["id"])
                for key, value in paths.items():
                    print("%s: %s" % (key, value))
            return 0
        if command == "validate":
            target = Path(args.artifacts)
            kind = args.kind
            if kind == "auto":
                if (target / "extraction.json").is_file():
                    kind = "citations"
                elif (target / "dataset_curation.json").is_file():
                    kind = "dataset"
                else:
                    print("error: no known artifacts in %s" % target, file=sys.stderr)
                    return 2
            if kind == "citations":
                loaded = _load_audit_dir(target)
                errors = validate_citation_audit(loaded["extraction"], loaded["verification"],
                                                 loaded["fact_check"])
                if errors:
                    print("invalid citation audit:")
                    for error in errors:
                        print("  " + error)
                    return 1
                print("citation audit artifacts: OK")
                return 0
            path = target / "dataset_curation.json"
            if not path.is_file():
                print("error: missing dataset_curation.json", file=sys.stderr)
                return 2
            result = json.loads(path.read_text(encoding="utf-8"))
            errors = validate_dataset_result(result)
            if errors:
                print("invalid dataset curation:")
                for error in errors:
                    print("  " + error)
                return 1
            print("dataset curation artifacts: OK")
            return 0
        if command == "list":
            print(json.dumps({"kind": args.kind, "runs": store.list_runs(args.kind, args.limit)},
                             indent=2, sort_keys=True))
            return 0
        if command == "show":
            found = None
            for kind in ("citations", "datasets"):
                found = store.load_run(kind, args.id)
                if found is not None:
                    break
            if found is None:
                print("error: run not found: %s" % args.id, file=sys.stderr)
                return 2
            print(json.dumps(found, indent=2, sort_keys=True))
            return 0
        if command == "status":
            print(json.dumps(store.status(), indent=2, sort_keys=True))
            return 0
    except (SchemaError, ValueError, OSError, json.JSONDecodeError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    return 2


def register(subparsers: argparse._SubParsersAction) -> None:  # type: ignore[attr-defined]
    parser = subparsers.add_parser(
        "literature", help="Citation auditing and schema-first dataset curation")
    parser.add_argument("literature_args", nargs=argparse.REMAINDER,
                        help="arguments for `literature` (use `peerforge literature --help`)")
    parser.set_defaults(func=_cmd_from_parent)


def _cmd_from_parent(args: argparse.Namespace) -> int:
    return main(list(getattr(args, "literature_args", []) or []))
