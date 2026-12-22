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

__version__ = '0.1.2'

FENCE = re.compile(r' {0,3}(`{3,}(?=[^`]*$)|~{3,})(.*)$')
ITEM = re.compile(r'( {0,3}(?:[-*+]|(\d{1,9})[.)]))( +|$)')
AUTOLINK = re.compile(r'<([A-Za-z][A-Za-z0-9+.-]{1,31}:[^\s<>]*|[^\s<>@]+@[^\s<>]+)>')
# HTML blocks: literal ones end at their closing tag, the others at the next blank line.
LITERAL = re.compile(r' {0,3}<(?:pre|script|style|textarea)(?=[\s>]|$)', re.I)
LITERAL_END = re.compile(r'</(?:pre|script|style|textarea)>', re.I)
BLOCK = re.compile(r' {0,3}</?(?:address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|details|'
                   r'dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|head|header|hr|html|'
                   r'iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|p|param|search|section|summary|'
                   r'table|tbody|td|tfoot|th|thead|title|tr|track|ul)(?=[\s>]|/>|$)', re.I)
LONE_TAG = re.compile(r' {0,3}<(?:/[A-Za-z][A-Za-z0-9-]*\s*|[A-Za-z][A-Za-z0-9-]*'
                      r'(?:\s+[A-Za-z_:][\w.:-]*(?:\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s"\'=<>`]+))?)*\s*/?)>\s*$')
ATX = re.compile(r' {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*$')
SETEXT = re.compile(r' {0,3}(=+|-+)[ \t]*$')
RULE = re.compile(r' {0,3}([-*_])[ \t]*(?:\1[ \t]*){2,}$')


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
        text = AUTOLINK.sub(r'\1', text)
        text = re.sub(r'<!--.*?-->|</?[A-Za-z][^>]*>', '', text)
        text = re.sub(r'(?<!\w)(_{1,3})(?=\S)(.+?)(?<=\S)\1(?!\w)', r'\2', text)
        shown.append(html.unescape(text))
        if index + 2 < len(parts):
            shown.append(parts[index + 2])
    return ''.join(shown)  # Spaces around a removed badge stay: GitHub keeps them in the anchor.


def slug(text):
    kept = (c for c in text.lower() if c in ' -_' or unicodedata.category(c)[0] in 'LMN')
    return ''.join(kept).replace(' ', '-')


def interrupts(item, rest):
    """Whether a list item may start directly below text: not when empty or numbered other than 1."""
    return bool(rest[item.end():].strip()) and item[2] in (None, '1')


def starts_block(rest):
    item = ITEM.match(rest)
    return bool(ATX.match(rest) or FENCE.match(rest) or RULE.match(rest) or html_block(rest, True)
                or re.match(r' {0,3}>', rest) or (item and interrupts(item, rest)))


def html_block(line, in_paragraph):
    """The pattern that ends the HTML block starting on this line, or None."""
    if re.match(r' {0,3}<!--', line):
        return re.compile('-->')
    if LITERAL.match(line):
        return LITERAL_END
    if BLOCK.match(line) or (LONE_TAG.match(line) and not in_paragraph):
        return re.compile(r'^\s*$')
    return None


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
    items = []  # Text columns of the open list items, outermost first.
    fence = None
    html_end = None  # What ends the open HTML block.
    column = 0  # Text column of the list item that holds the open fence or HTML block.
    paragraph = 0  # Length of the paragraph directly above the current line.
    loose = False  # Directly above is text in a list item or quote, which plain text continues.

    def add(level, source, start):
        base = anchor = slug(heading_text(source))
        while anchor in used:
            used[base] += 1
            anchor = f'{base}-{used[base]}'
        used[anchor] = 0
        sections.append(Section(level, anchor, start))

    for index in range(frontmatter_end(lines), len(lines)):
        line = lines[index]
        text = line.lstrip(' \t')
        indent = len(line[:len(line) - len(text)].expandtabs(4))
        line = ' ' * indent + text
        if not text.strip():
            if html_end and html_end.search(''):
                html_end = None
            paragraph, loose = 0, False
            continue
        if indent < column:  # The list item ended, and its fence or HTML block with it.
            fence = html_end = None
            column = 0
        if html_end:
            if html_end.search(line):
                html_end = None
            continue
        if fence:
            mark = FENCE.match(line[column:])
            if mark and mark[1][0] == fence[0] and len(mark[1]) >= len(fence) and not mark[2].strip():
                fence = None
            continue

        after_text = paragraph > 0 or loose
        inside = [start for start in items if start <= indent]
        rest = line[inside[-1] if inside else 0:]
        sibling = len(inside) < len(items) and bool(ITEM.match(rest))  # The next item of an open list.
        if (loose or len(inside) < len(items)) and after_text and not sibling and not starts_block(rest):
            paragraph, loose = 0, True
            continue
        if len(inside) < len(items):
            paragraph = 0
        items, loose, new_item = inside, False, False
        while not RULE.match(rest):
            item = ITEM.match(rest)
            if not item or (after_text and not sibling and not interrupts(item, rest)):
                break
            # Five or more spaces after the marker are one space and indented code.
            width = len(item[1]) + (len(item[3]) if 1 <= len(item[3]) <= 4 else 1)
            items = items + [(items[-1] if items else 0) + width]
            rest = rest[width:]
            after_text, paragraph, new_item = False, 0, True

        column = items[-1] if items else 0
        mark = FENCE.match(rest)
        if mark:
            fence, paragraph = mark[1], 0
            continue
        opening = html_block(rest, after_text)
        if opening:
            html_end, paragraph = None if opening.search(rest) else opening, 0
            continue
        column = 0
        quote = re.match(r' {0,3}>(.*)', rest)
        if quote:
            inner = quote[1][1:] if quote[1][:1] == ' ' else quote[1]
            paragraph, loose = 0, bool(inner.strip()) and not any(p.match(inner) for p in (ATX, FENCE, RULE))
            continue
        atx = ATX.match(rest)
        if atx:
            title = re.sub(r'(^|[ \t]+)#+$', '', atx[2] or '')
            if title and not new_item:
                add(len(atx[1]), title, index)
            paragraph = 0
            continue
        underline = SETEXT.match(rest)
        if underline and paragraph:
            if paragraph == 1:
                add(1 if underline[1][0] == '=' else 2, lines[index - 1], index - 1)
            paragraph = 0
        elif RULE.match(rest):
            paragraph = 0
        elif new_item:
            loose = bool(rest.strip())
        elif paragraph or not re.match(r' {4}| {0,3}\|', rest):  # Not indented code, not a table.
            paragraph += 1

    open_sections = []
    for section in sections:
        while open_sections and open_sections[-1].level >= section.level:
            open_sections.pop().end = section.start
        open_sections.append(section)
    for section in open_sections:
        section.end = len(lines)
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
