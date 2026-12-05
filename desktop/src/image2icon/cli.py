from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from .project import Project, StageError
from .providers import PROVIDERS, get_provider
from .stages import enhance as enhance_stage
from .stages import finish as finish_stage
from .stages import package as package_stage
from .stages import prepare as prepare_stage
from .stages import variants as variants_stage


def _add_prepare(p):
    p.add_argument("--remove-bg", action="store_true")
    p.add_argument("--main-subject", action="store_true", help="keep only the largest foreground cluster (implies --remove-bg)")
    p.add_argument("--tolerance", type=int, default=24)
    p.add_argument("--rotate", type=float, default=0.0)
    p.add_argument("--padding", type=float, default=0.06)
    p.add_argument("--no-align", action="store_true")
    p.add_argument("--size", type=int, default=1024)


def _add_enhance(p):
    p.add_argument("--provider", choices=sorted(PROVIDERS))
    p.add_argument("--prompt", default="")
    p.add_argument("--no-tag", action="store_true")


def _add_variants(p):
    p.add_argument("--mono", action="store_true", help="black/white symbolic variants instead of keeping colours")
    p.add_argument("--border", type=int, default=0, help="contrast border width in px")
    p.add_argument("--icon-size", type=int, choices=(512, 1024), default=1024)


def _add_finish(p):
    p.add_argument("--name")
    p.add_argument("--tags", help="comma separated tags overriding derived ones")
    p.add_argument("--no-store", action="store_true", help="skip the internal database")
    p.add_argument("--export", help="export directory")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="image2icon")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("run", help="run all stages")
    p.add_argument("image")
    p.add_argument("--project", help="project directory (default: temp dir)")
    p.add_argument("--yes", action="store_true", help="approve the review gate without prompting")
    _add_prepare(p), _add_enhance(p), _add_variants(p), _add_finish(p)

    p = sub.add_parser("prepare"); p.add_argument("image"); p.add_argument("--project", required=True); _add_prepare(p)
    p = sub.add_parser("enhance"); p.add_argument("--project", required=True); _add_enhance(p)
    p = sub.add_parser("variants"); p.add_argument("--project", required=True); _add_variants(p)
    p = sub.add_parser("review"); p.add_argument("--project", required=True); p.add_argument("--approve", action="store_true")
    p = sub.add_parser("package"); p.add_argument("--project", required=True)
    p = sub.add_parser("finish"); p.add_argument("--project", required=True); _add_finish(p)
    return ap


def _prepare(a, proj, image):
    prepare_stage.prepare(
        proj, image, size=a.size, remove_bg=a.remove_bg, tolerance=a.tolerance, main_subject=a.main_subject,
        rotate=a.rotate, padding=a.padding, align=not a.no_align,
    )


def _enhance(a, proj):
    prov = get_provider(a.provider) if a.provider else None
    res = enhance_stage.enhance(proj, prov, a.prompt, tag=not a.no_tag)
    for w in res["warnings"]:
        print(f"warning: {w}", file=sys.stderr)


def _variants(a, proj):
    variants_stage.build_variants(proj, mono=a.mono, border=a.border, icon_size=a.icon_size)


def _finish(a, proj, default_name):
    tags = None
    if a.tags:
        tags = {"use": [t.strip() for t in a.tags.split(",") if t.strip()]}
    res = finish_stage.finish(
        proj, a.name or default_name, tags=tags, save_internal=not a.no_store, export_dir=a.export,
    )
    print(f"final: {res['dir']}" + (f"\nexported: {res['exported']}" if res["exported"] else ""))


def _review(proj, auto_yes: bool) -> bool:
    info = proj.get("variants")
    print("Review the previews, then approve to build the SVG:")
    for theme, f in info["files"].items():
        print(f"  {theme}: {proj.path(f['icon'])}")
    if auto_yes:
        return True
    return input("Proceed to build the scalable SVG? [y/N] ").strip().lower() in ("y", "yes")


def run(args) -> int:
    cmd = args.cmd
    if cmd == "run":
        root = args.project or tempfile.mkdtemp(prefix="image2icon-")
        proj = Project(root)
        _prepare(args, proj, args.image)
        _enhance(args, proj)
        _variants(args, proj)
        if not _review(proj, args.yes):
            print("Not approved; resume later with `image2icon review/package/finish`.")
            return 1
        variants_stage.approve(proj)
        package_stage.build_svg(proj)
        _finish(args, proj, Path(args.image).stem)
        return 0
    proj = Project(args.project)
    if cmd == "prepare":
        _prepare(args, proj, args.image)
    elif cmd == "enhance":
        _enhance(args, proj)
    elif cmd == "variants":
        _variants(args, proj)
    elif cmd == "review":
        if not args.approve and not _review(proj, False):
            return 1
        variants_stage.approve(proj)
    elif cmd == "package":
        package_stage.build_svg(proj)
    elif cmd == "finish":
        src = proj.get("prepare", {}).get("source", "icon")
        _finish(args, proj, Path(src).stem)
    return 0


def main(argv=None) -> int:
    try:
        return run(build_parser().parse_args(argv))
    except (StageError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
