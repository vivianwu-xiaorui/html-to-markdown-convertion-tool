"""Convert local HTML files and folders to Markdown."""
import argparse
import json
import shutil
import sys
from pathlib import Path

from .converter import clean_filename, convert_html


def convert_path(source, output, *, copy_assets=False, **options):
    source, output = Path(source).absolute(), Path(output).absolute()
    if source.is_symlink() or (hasattr(source, 'is_junction') and source.is_junction()):
        raise ValueError('Input must not be a symbolic link')
    source, output = source.resolve(), output.resolve()
    if not source.exists():
        raise ValueError(f'Input does not exist: {source}')
    if output.exists():
        raise ValueError(f'Output already exists; choose a new path: {output}')
    if source == output or source in output.parents or output in source.parents:
        raise ValueError('Input and output must not overlap')
    if source.is_file() and source.suffix.lower() not in {'.html', '.htm'}:
        raise ValueError('Input file must have an .html or .htm extension')
    if source.is_file() and output.suffix.lower() != '.md':
        raise ValueError('Output for a single file must have an .md extension')
    candidates = sorted(source.rglob('*')) if source.is_dir() else [source]
    if any(p.is_symlink() or (hasattr(p, 'is_junction') and p.is_junction()) for p in candidates):
        raise ValueError('Linked files and directories are not supported')
    plan, destinations = [], set()
    for path in candidates:
        if not path.is_file() or any(part.startswith('.') for part in path.relative_to(source if source.is_dir() else source.parent).parts):
            continue
        is_html = path.suffix.lower() in {'.htm', '.html'}
        if not is_html and not copy_assets:
            continue
        relative = path.relative_to(source) if source.is_dir() else Path(path.name)
        target = output / (relative.with_name(clean_filename(path)) if is_html else relative) if source.is_dir() else output
        key = str(target).casefold()
        if key in destinations:
            raise ValueError(f'Output filename collision: {target}')
        destinations.add(key)
        plan.append((path, target, is_html))
    if not any(is_html for _, _, is_html in plan):
        raise ValueError('No HTML files found')
    # Convert everything before writing, so decoding/conversion errors leave no output.
    converted = {path: convert_html(path.read_text(encoding='utf-8-sig'), **options)
                 for path, _, is_html in plan if is_html}
    for path, target, is_html in plan:
        target.parent.mkdir(parents=True, exist_ok=True)
        if is_html:
            with target.open('x', encoding='utf-8', newline='\n') as stream:
                stream.write(converted[path])
        else:
            with path.open('rb') as incoming, target.open('xb') as outgoing:
                shutil.copyfileobj(incoming, outgoing)
    return len(converted)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path, help='Local HTML file or folder')
    parser.add_argument('output', type=Path, help='New .md file or output folder')
    parser.add_argument('--copy-assets', action='store_true', help='Copy non-hidden non-HTML files for folder inputs')
    parser.add_argument('--metadata', action='store_true', help='Include YAML title and existing page ID')
    parser.add_argument('--heading-dividers', action='store_true', help='Add dividers below the second distinct heading level')
    parser.add_argument('--keep-comments', action='store_true', help='Keep Flare content conditioned as Comments')
    parser.add_argument('--variables', type=Path, help='JSON object mapping Flare variable names to strings')
    args = parser.parse_args(argv)
    try:
        variables = json.loads(args.variables.read_text(encoding='utf-8-sig')) if args.variables else {}
        if not isinstance(variables, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in variables.items()):
            raise ValueError('Variables must be a JSON object of string names and values')
        count = convert_path(args.input, args.output, copy_assets=args.copy_assets,
                             metadata=args.metadata, heading_dividers=args.heading_dividers,
                             remove_comments=not args.keep_comments, variables=variables)
    except (OSError, ValueError, UnicodeError) as error:
        print(f'Error: {error}', file=sys.stderr)
        return 1
    print(f'Converted {count} HTML file(s) to {args.output}')
    return 0
