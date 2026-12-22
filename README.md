# mdsect

Read only the part of a Markdown file you need. `mdsect` lists a file's sections with their sizes, then prints the ones you pick. It is made for coding agents, which otherwise load a 140 KB guide to find one paragraph, and works the same from any agent, model or shell.

```console
$ mdsect docs/guide.md
docs/guide.md  48.3 KB, 5 sections
#guide  48.3 KB
  #install  3.1 KB
    #macos  1.2 KB
  #configuration  31.9 KB
  #troubleshooting  12.8 KB

$ mdsect docs/guide.md#macos
### macOS
...
```

A section includes its subsections. The anchors are the ones GitHub gives headings, so a link such as `[macOS](docs/guide.md#macos)` in your docs is also the argument for `mdsect`.

| Command | Prints |
|---|---|
| `mdsect a.md b.md` | the section list of each file |
| `mdsect a.md#install` | one section |
| `mdsect a.md#install a.md#usage b.md#api` | several sections, each part once |
| `mdsect a.md#` | the text before the first heading |

An unknown anchor prints similar ones and exits with status 1.

## Install

One Python file, Python 3.9 or newer, no dependencies.

```sh
uv tool install git+https://github.com/dasomji/mdsect
# or
pipx install git+https://github.com/dasomji/mdsect
```

Or copy `mdsect.py` to a folder on your `PATH` as `mdsect` and make it executable.

## Tell your agent

Add this to your `AGENTS.md` or `CLAUDE.md`:

```markdown
- Markdown files: run `mdsect <file>` to list the sections with sizes, then `mdsect <file>#<anchor>` for the ones you need. For a link like `docs/guide.md#install`, run `mdsect docs/guide.md#install` directly. Read a whole file only when you need all of it.
```

It works best when your docs link to exact sections instead of whole files.

## Limits

- Headings written as raw HTML (`<h2>`) are not listed.
- An underlined heading (`Title` above `=====`) is recognised when its text is one line.
- Printed sections are never shortened. Check the size in the list first if your agent cuts off long output.

## Develop

```sh
python3 -m unittest discover -s tests
```

## Licence

MIT
