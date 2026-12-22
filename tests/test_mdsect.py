from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import mdsect  # noqa: E402

GUIDE = """---
title: x
# not a heading
---
Intro text.

# Guide

Welcome.

## Install

```sh
# not a heading
```

### macOS

Use brew.

## Usage

Run it.

## Usage

Again.
"""


def anchors(text):
    return [(section.level, section.anchor) for section in mdsect.parse(text)[1]]


class Parse(unittest.TestCase):
    def test_levels_and_repeated_headings(self):
        self.assertEqual(anchors(GUIDE), [(1, 'guide'), (2, 'install'), (3, 'macos'), (2, 'usage'), (2, 'usage-1')])

    def test_repeated_heading_skips_a_taken_anchor(self):
        self.assertEqual([a for _, a in anchors('# A\n# A 1\n# A\n')], ['a', 'a-1', 'a-2'])

    def test_github_anchors(self):
        for title, expected in {
            'Owner email (SWITCH-203)': 'owner-email-switch-203',
            '`GET /v3/sync-status` & more': 'get-v3sync-status--more',
            '[Docs](https://example.com/a_b) here': 'docs-here',
            '_Emphasis_ and snake_case': 'emphasis-and-snake_case',
            '`_private_` name': '_private_-name',
            'Über größere Änderungen': 'über-größere-änderungen',
            'A &amp; B': 'a--b',
            'Closed ##': 'closed',
            'C#': 'c',
            'Contact <support@example.com>': 'contact-supportexamplecom',
            'See <https://e.org/a>': 'see-httpseorga',
            'Tool [![build](https://e.org/b.svg)](https://e.org)': 'tool-',
            'Clone it <!-- omit in toc -->': 'clone-it-',
        }.items():
            with self.subTest(title):
                self.assertEqual(anchors(f'## {title}\n'), [(2, expected)])

    def test_fences(self):
        text = '````md\n```\n# no\n```\n# no\n````\n~~~\n# no\n```\n~~~\n# Yes\n```js\n# no\n```js\n# no\n```\n## Also\n'
        self.assertEqual([a for _, a in anchors(text)], ['yes', 'also'])

    def test_inline_code_line_is_not_a_fence(self):
        self.assertEqual(anchors('```x``` text\n# Yes\n'), [(1, 'yes')])

    def test_fence_opened_on_a_list_item_line(self):
        self.assertEqual(anchors('- ```md\n  # no\n  ```\n\n## Install\n'), [(2, 'install')])
        self.assertEqual(anchors('1. ~~~\n   # no\n   ~~~\n# A\n'), [(1, 'a')])
        self.assertEqual(anchors('- ```\n  never closed\n\n# A\n'), [(1, 'a')])

    def test_later_sections_survive_what_happens_in_a_list(self):
        for text in ('- ```python\n\tprint("hello")\n  ```\n\n## Install\n',
                     '- <span>Optional\n</span>\n## Install\n',
                     '1. a\n2. ```\n   # no\n   ```\n## Install\n',
                     '> # q\nInstall\n---\n',
                     '10. step\n\n    ```\n    # no\n    ```\n\n## Install\n',
                     '- a\n  - b\n\n    ```\n# Install\n'.replace('# I', '## I'),
                     '- a\n\n  <pre>\n  # no\n## Install\n'):
            with self.subTest(text):
                self.assertEqual(anchors(text), [(2, 'install')])

    def test_headings_in_html_blocks_are_literal(self):
        self.assertEqual(anchors('# Setup\n\n<pre>\n# no\n\n# no\n</pre>\n\n# Usage\n'), [(1, 'setup'), (1, 'usage')])
        self.assertEqual(anchors('<details>\n# no\n\n# Yes\n</details>\n'), [(1, 'yes')])

    def test_html_comments(self):
        self.assertEqual(anchors('<!-- one line -->\n# A\n<!--\n# no\n-->\n# B\n'), [(1, 'a'), (1, 'b')])

    def test_underlined_headings(self):
        self.assertEqual(anchors('Title\n=====\n\nPart\n---\n\ntext\n'), [(1, 'title'), (2, 'part')])

    def test_rules_lists_and_tables_are_not_headings(self):
        for text in ('text\n\n---\n', '\n---\n---\n', '- item\n---\n', 'a\nb\n---\n', '| a | b |\n---\n', '#hashtag\n', '#\n'):
            with self.subTest(text):
                self.assertEqual(anchors(text), [])

    def test_windows_line_endings_and_empty_file(self):
        self.assertEqual(anchors('# A\r\n\r\n## B\r\n'), [(1, 'a'), (2, 'b')])
        self.assertEqual(anchors(''), [])


class Command(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / 'guide.md').write_text(GUIDE, encoding='utf-8')
        (self.folder / 'other.md').write_text('# Other\n\nText.\n', encoding='utf-8')

    def run_tool(self, *arguments):
        return subprocess.run([sys.executable, str(ROOT / 'mdsect.py'), *arguments], cwd=self.folder,
                              capture_output=True, encoding='utf-8')

    def test_outline(self):
        result = self.run_tool('guide.md')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.splitlines(), [
            f'guide.md  {len(GUIDE) - 1} B, 5 sections', '#  45 B  (text before the first heading)',
            '#guide  115 B', '  #install  60 B', '    #macos  21 B', '  #usage  18 B', '  #usage-1  16 B'])

    def test_section_includes_subsections(self):
        self.assertEqual(self.run_tool('guide.md#install').stdout,
                         '## Install\n\n```sh\n# not a heading\n```\n\n### macOS\n\nUse brew.\n')

    def test_several_sections_print_each_part_once(self):
        result = self.run_tool('guide.md#macos', 'guide.md#usage-1', 'guide.md#install', 'guide.md#install')
        self.assertEqual(result.stdout.count('Use brew.'), 1)
        self.assertIn('Again.', result.stdout)
        self.assertNotIn('Run it.', result.stdout)

    def test_several_files(self):
        result = self.run_tool('guide.md#usage', 'other.md#other')
        self.assertEqual(result.stdout,
                         '==> guide.md <==\n## Usage\n\nRun it.\n\n==> other.md <==\n# Other\n\nText.\n')

    def test_text_before_first_heading(self):
        self.assertTrue(self.run_tool('guide.md#').stdout.endswith('---\nIntro text.\n'))

    def test_heading_text_and_encoded_anchor(self):
        self.assertIn('Use brew.', self.run_tool('guide.md#macOS').stdout)
        (self.folder / 'de.md').write_text('# Über uns\n\nHallo\n', encoding='utf-8')
        self.assertIn('Hallo', self.run_tool('de.md#%C3%BCber-uns').stdout)

    def test_unknown_section_suggests_and_prints_nothing(self):
        result = self.run_tool('guide.md#usage', 'guide.md#instal')
        self.assertEqual((result.returncode, result.stdout), (1, ''))
        self.assertIn('no section #instal. Similar: #install', result.stderr)

    def test_unreadable_files(self):
        (self.folder / 'binary.md').write_bytes(b'\xff\xfe\x00')
        for name in ('missing.md', 'binary.md', '.'):
            with self.subTest(name):
                result = self.run_tool(name)
                self.assertEqual(result.returncode, 1)
                self.assertNotIn('Traceback', result.stderr)

    def test_list_and_section_of_one_file_is_refused(self):
        self.assertEqual(self.run_tool('guide.md', 'guide.md#usage').returncode, 1)

    def test_file_name_containing_a_hash(self):
        (self.folder / 'c#.md').write_text('# Sharp\n', encoding='utf-8')
        self.assertIn('#sharp', self.run_tool('c#.md').stdout)

    def test_help_version_and_no_arguments(self):
        self.assertEqual(self.run_tool('--help').returncode, 0)
        self.assertEqual(self.run_tool('--version').stdout, f'mdsect {mdsect.__version__}\n')
        self.assertEqual(self.run_tool().returncode, 2)


if __name__ == '__main__':
    unittest.main()
