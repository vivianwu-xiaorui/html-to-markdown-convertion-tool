import unittest
from html_to_markdown.heading_dividers import repair_heading_dividers
from html_to_markdown.converter import add_header_dividers


class HeadingDividerTests(unittest.TestCase):
    def test_converter_places_divider_below_first_and_later_h2(self):
        result = add_header_dividers("# Title\n\n## First\n\nText\n\n## Second\n\nMore")
        self.assertIn("## First\n\n---\n", result)
        self.assertIn("## Second\n\n---\n", result)
        self.assertNotIn("---\n##", result)
        self.assertEqual(add_header_dividers(result), result)

    def test_second_highest_present_level(self):
        for levels in [(2, 3, 4), (1, 3, 5), (3, 5, 6)]:
            source = "\n\n".join("#" * level + " Heading\n\nBody" for level in levels)
            result = add_header_dividers(source)
            self.assertEqual(result.count("---"), 1)
            self.assertIn("#" * levels[1] + " Heading\n\n---\n", result)
            self.assertEqual(add_header_dividers(result), result)

    def test_single_level_has_no_added_divider(self):
        for source in ["No headings", "## First\n\nText\n\n## Second"]:
            self.assertEqual(add_header_dividers(source), source)

    def test_protected_headings_do_not_select_level(self):
        source = '---\ntitle: Test\n# Metadata\n---\n\n```md\n# Code\n```\n\n~~~md\n## Code\n~~~\n\n### Title\n\n##### Section\n\nBody'
        result = add_header_dividers(source)
        self.assertEqual(result, source.replace('##### Section\n', '##### Section\n\n---\n\n'))

    def test_move_before_anchored_heading(self):
        source = 'Text\n\n---\n<a id="target"></a>\n## Title\n\nBody\n'
        result = repair_heading_dividers(source)
        self.assertIn('<a id="target"></a>\n## Title\n\n---\n', result)
        self.assertEqual(result.count('---'), 1)
        self.assertEqual(repair_heading_dividers(result), result)

    def test_existing_below_divider_not_duplicated(self):
        result = repair_heading_dividers('Text\n\n---\n## Title\n\n---\n\nBody')
        self.assertEqual(result.count('---'), 1)
        self.assertIn('## Title\n\n---', result)

    def test_parent_heading_divider_stays(self):
        source = '## Parent\n\n---\n\n### Child\n\nBody'
        self.assertEqual(repair_heading_dividers(source), source)

    def test_metadata_code_and_table_unchanged(self):
        source = '---\ntitle: Test\n---\n\n## Title\n\n```text\n---\n## Literal\n```\n\n| A | B |\n| --- | --- |\n'
        self.assertEqual(repair_heading_dividers(source), source)

    def test_tilde_fence_unchanged(self):
        source = '~~~md\n---\n## Literal\n~~~\n'
        self.assertEqual(repair_heading_dividers(source), source)

    def test_crlf_and_heading_without_final_newline(self):
        source = 'Text\r\n\r\n---\r\n## Title'
        result = repair_heading_dividers(source)
        self.assertIn('## Title\r\n\r\n---\r\n', result)
        self.assertNotIn('\n', result.replace('\r\n', ''))

    def test_leading_rule_is_not_metadata(self):
        result = repair_heading_dividers('---\n## Title\n\nBody\n')
        self.assertTrue(result.startswith('## Title\n\n---\n'))


if __name__ == '__main__':
    unittest.main()
