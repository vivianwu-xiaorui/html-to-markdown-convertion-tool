# HTML to Markdown

A Python command-line tool for converting local HTML files and documentation folders to Markdown. Includes handling for MadCap Flare content, pipe tables, nested lists, note callouts, anchors, and CLI code blocks.

## Install

Requires Python 3.10 or newer. From this folder:

```sh
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -e .
```

## Convert

```sh
html-to-markdown examples/sample.html output/sample.md
html-to-markdown ./html-source ./markdown-output --copy-assets
python -m html_to_markdown ./html-source ./markdown-output --metadata --heading-dividers
```

The output path must not exist. Input and output folders must not overlap. The tool reads UTF-8 HTML, finds `.html` and `.htm` files recursively, and preserves subfolders. HTML filename spaces become hyphens; matching local HTML links become Markdown links. Image paths and asset filenames retain their directory structure. External URLs remain unchanged. No web pages are downloaded.

Markdown without publishing metadata is the default. `--metadata` adds YAML with the title and a page ID only when the HTML already supplies one. `--heading-dividers` adds dividers below the second distinct heading level. `--variables variables.json` supplies a JSON mapping of Flare variable names to values. Comment-conditioned Flare content is removed unless `--keep-comments` is passed.

`--copy-assets` copies all non-hidden, non-HTML files in a directory input, not only images. Use a source directory containing only content you intend to distribute. Symlinks and junctions are rejected. Filename collisions fail before output is written. Read/convert errors also fail before writing; an I/O error during writing can leave partial output, so choose a new output path after correcting the problem.

## Examples and tests

```sh
python -m unittest discover -s tests -v
```

The examples and tests use synthetic content. The conversion engine is adapted from an existing documentation conversion script, with hardcoded product variables and workstation paths removed. Heading-divider repair and table handling are retained.

## Limits

- This is a content converter, not a browser or a pixel-perfect layout renderer. JavaScript is not executed.
- Complex tables, merged cells, and unusual HTML require review after conversion.
- Local links to files outside the supplied input tree are retained; their targets are not copied. Heading fragments are preserved and may require review in your Markdown renderer.
- Converted content is not an HTML sanitizer. Use a trusted Markdown renderer with its normal sanitization settings.
- The command-line folder workflow processes documents sequentially.

## Publishing this repository

The folder is prepared for a standalone GitHub repository. No GitHub repository has been created or uploaded. Review the code and choose a license before publishing; no redistribution license has been selected yet. A public repository alone does not grant permission to reuse its code.

From this folder, after that review:

```sh
git init
git add .
git commit -m "Initial HTML to Markdown converter"
```

Create an empty GitHub repository and follow GitHub's instructions to add its remote and push. Do not include your real documentation exports, credentials, or generated output.
