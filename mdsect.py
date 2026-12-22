#!/usr/bin/env python3
"""List the sections of a Markdown file with their sizes, or print only the sections you need.

  mdsect docs/guide.md                 list every section as #anchor and size
  mdsect docs/guide.md#install         print one section, subsections included
  mdsect a.md#install b.md#usage       print several sections
  mdsect docs/guide.md#                print the text before the first heading

Anchors are the ones GitHub gives headings, so a Markdown link target works as it is.
"""
import difflib
import html
import os
import re
import sys
import unicodedata
from urllib.parse import unquote

__version__ = '0.1.0'

FENCE = re.compile(r' {0,3}(`{3,}(?=[^`]*$)|~{3,})(.*)$')
ATX = re.compile(r' {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*$')
SETEXT = re.compile(r' {0,3}(=+|-+)[ \t]*$')
# Lines that cannot be the text of an underlined heading: lists, quotes, tables, HTML, indented code.
NOT_TEXT = re.compile(r' {4}|\t| {0,3}(?:[-*+][ \t]|\d+[.)][ \t]|[>|<])')


class Failure(Exception):
    pass


class Section:
    def __init__(self, level, anchor, start):
        self.level, self.anchor, self.start, self.end = level, anchor, start, None


def heading_text(source):
    """The text a reader sees: no links, images, tags or emphasis marks; code stays as written."""
    parts = re.split(r'(`+)(.+?)\1', source.strip())
    shown = []
    for index in range(0, len(parts), 3):
        text = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', parts[index])
        text = re.sub(r'\[([^\]]*)\](?:\([^)]*\)|\[[^\]]*\])', r'\1', text)
        text = re.sub(r'<!--.*?-->|</?[A-Za-z][^>]*>', '', text)
        text = re.sub(r'(?<!\w)(_{1,3})(?=\S)(.+?)(?<=\S)\1(?!\w)', r'\2', text)
        shown.append(html.unescape(text))
        if index + 2 < len(parts):
            shown.append(parts[index + 2])
    return ''.join(shown)  # Spaces around a removed badge stay: GitHub keeps them in the anchor.


def slug(text):
    kept = (c for c in text.lower() if c in ' -_' or unicodedata.category(c)[0] in 'LMN')
    return ''.join(kept).replace(' ', '-')


def frontmatter_end(lines):
    if lines and lines[0].rstrip() == '---':
        for index in range(1, len(lines)):
            if lines[index].rstrip() in ('---', '...'):
                return index + 1
    return 0


def parse(text):
    """Return the lines and the sections in document order."""
    lines = text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
    if lines[-1] == '':
        lines.pop()
    sections, used = [], {}
    fence = None
    comment = False
    paragraph = 0  # Length of the paragraph directly above the current line.

    def add(level, source, start):
        base = anchor = slug(heading_text(source))
        while anchor in used:
            used[base] += 1
            anchor = f'{base}-{used[base]}'
        used[anchor] = 0
        sections.append(Section(level, anchor, start))

    for index in range(frontmatter_end(lines), len(lines)):
        line = lines[index]
        above, paragraph = paragraph, 0
        if comment:
            comment = '-->' not in line
            continue
        mark = FENCE.match(line)
        if fence:
            if mark and mark[1][0] == fence[0] and len(mark[1]) >= len(fence) and not mark[2].strip():
                fence = None
            continue
        if mark:
            fence = mark[1]
            continue
        if re.match(r' {0,3}<!--', line):
            comment = '-->' not in line
            continue
        atx = ATX.match(line)
        if atx:
            title = re.sub(r'(^|[ \t]+)#+$', '', atx[2] or '')
            if title:
                add(len(atx[1]), title, index)
            continue
        underline = SETEXT.match(line)
        if underline and above == 1:
            add(1 if underline[1][0] == '=' else 2, lines[index - 1], index - 1)
            continue
        if line.strip() and (above or not NOT_TEXT.match(line)):
            paragraph = above + 1

    for index, section in enumerate(sections):
        section.end = next((later.start for later in sections[index + 1:] if later.level <= section.level), len(lines))
    return lines, sections


def size(lines):
    count = len('\n'.join(lines).encode('utf-8', 'surrogatepass'))
    return f'{count} B' if count < 1000 else f'{count / 1000:.1f} KB'


def load(path):
    try:
        with open(path, encoding='utf-8-sig', newline='') as file:
            return parse(file.read())
    except UnicodeDecodeError:
        raise Failure(f'{path}: not a UTF-8 text file')
    except OSError as error:
        raise Failure(f'{path}: {error.strerror}')


def outline(path, lines, sections):
    noun = 'section' if len(sections) == 1 else 'sections'
    shown = [f'{path}  {size(lines)}, {len(sections)} {noun}']
    before = lines[:sections[0].start] if sections else lines
    if any(line.strip() for line in before):
        shown.append(f'#  {size(before)}  (text before the first heading)')
    top = min((section.level for section in sections), default=1)
    for section in sections:
        shown.append(f'{"  " * (section.level - top)}#{section.anchor}  {size(lines[section.start:section.end])}')
    return '\n'.join(shown)


def find(path, sections, anchor):
    wanted = unquote(anchor)
    known = {section.anchor: section for section in sections}
    match = known.get(wanted) or known.get(slug(wanted.strip()))
    if match:
        return match
    close = difflib.get_close_matches(slug(wanted), known, n=5, cutoff=0.5)
    close += [name for name in known if slug(wanted) in name and name not in close][:5]
    hint = ('Similar: ' + ', '.join(f'#{name}' for name in close)) if close else f'List them with: mdsect {path}'
    raise Failure(f'{path}: no section #{anchor}. {hint}')


def split_target(target):
    """Split FILE#anchor. A file whose own name contains # wins when it exists."""
    if '#' not in target or os.path.isfile(target):
        return target, None
    path, anchor = target.split('#', 1)
    return path, anchor


def run(targets):
    order, wanted = [], {}
    for target in targets:
        path, anchor = split_target(target)
        if path not in wanted:
            order.append(path)
            wanted[path] = []
        wanted[path].append(anchor)
    output = []
    for path in order:
        lines, sections = load(path)
        anchors = wanted[path]
        if None in anchors:
            if len(set(anchors)) > 1:
                raise Failure(f'{path}: ask for the list or for sections, not both')
            output.append(outline(path, lines, sections))
            continue
        spans = []
        for anchor in anchors:
            if anchor == '':
                spans.append((0, sections[0].start if sections else len(lines)))
            else:
                section = find(path, sections, anchor)
                spans.append((section.start, section.end))
        # Each part once: skip a section that lies inside another requested one.
        spans = [span for index, span in enumerate(spans)
                 if span not in spans[:index]
                 and not any(other != span and other[0] <= span[0] and span[1] <= other[1] for other in spans)]
        text = '\n\n'.join('\n'.join(lines[start:end]).strip('\n') for start, end in spans)
        output.append(f'==> {path} <==\n{text}' if len(order) > 1 else text)
    return '\n\n'.join(output)


def main(arguments=None):
    arguments = sys.argv[1:] if arguments is None else arguments
    if arguments == ['--version']:
        print(f'mdsect {__version__}')
        return 0
    if not arguments or arguments[0] in ('-h', '--help'):
        print(__doc__.strip(), file=sys.stdout if arguments else sys.stderr)
        return 0 if arguments else 2
    try:
        text = run(arguments)
    except Failure as error:
        print(f'mdsect: {error}', file=sys.stderr)
        return 1
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        print(text, flush=True)
    except BrokenPipeError:  # The reader, such as head, has seen enough.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return 0


if __name__ == '__main__':
    sys.exit(main())
