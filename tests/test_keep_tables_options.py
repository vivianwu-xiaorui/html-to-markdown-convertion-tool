import re
import unittest

from bs4 import BeautifulSoup
from html_to_markdown.converter import (
    convert_table,
    escape_markdown_table_cell,
)


class TableOptionTests(unittest.TestCase):
    def test_options_remain_in_one_cell(self):
        command = 'set security-mode {no |encrypted | signed}'
        for content in (
            command,
            f'<p>{command}</p>',
            f'<div><div><p>{command}</p></div></div>',
            f'<ul><li><p>{command}</p><ul><li>{command}</li></ul></li></ul>',
            f'<p><code>{command}</code></p>',
            f'<p><a href="#mode">{command}</a></p>',
        ):
            with self.subTest(content=content):
                html = (
                    '<table><tr><th>Variable</th><th>Description</th><th>Default</th></tr>'
                    f'<tr><td>{content}</td><td>Choose mode</td><td>no</td></tr></table>'
                )
                result = convert_table(BeautifulSoup(html, 'html.parser').table)
                self.assertNotIn('\\\\|', result)
                self.assertIn(r'{no \|encrypted \| signed}', result)
                for row in result.splitlines():
                    self.assertEqual(len(re.split(r'(?<!\\)\|', row)[1:-1]), 3)

    def test_escaping_is_idempotent(self):
        text = r'{no |encrypted \| signed}'
        escaped = escape_markdown_table_cell(text)
        self.assertEqual(escaped, r'{no \|encrypted \| signed}')
        self.assertEqual(escape_markdown_table_cell(escaped), escaped)


if __name__ == '__main__':
    unittest.main()
