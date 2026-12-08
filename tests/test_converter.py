import tempfile
import unittest
from pathlib import Path
from html_to_markdown import convert_html
from html_to_markdown.cli import convert_path, main

class ConverterTests(unittest.TestCase):
    def test_local_links_and_external_urls(self):
        result = convert_html('<p><a href="Some Page.HTML?q=1#section">Local</a><a href="https://example.com/page.html">Web</a><img src="Resources/Images/my image.png"></p>')
        self.assertIn('Some-Page.md?q=1#section', result)
        self.assertIn('https://example.com/page.html', result)
        self.assertIn('Resources/Images/my%20image.png', result)

    def test_no_fake_metadata_and_optional_metadata(self):
        self.assertEqual(convert_html('<h1>Hello</h1>'), '# Hello\n')
        result=convert_html('<h1>Hello</h1>', metadata=True)
        self.assertIn('title: "Hello"', result)
        self.assertNotIn('id:', result)

    def test_variables_do_not_leak_between_documents(self):
        html='<p><MadCap:variable name="Product.Name"></MadCap:variable></p>'
        self.assertIn('First', convert_html(html, variables={'Product.Name':'First'}))
        self.assertNotIn('First', convert_html(html))

    def test_main_content_and_cli_code(self):
        result=convert_html('<body><nav>Ignore</nav><div id="mc-main-content"><h1>Guide</h1><p class="CLI_0">config example</p><p class="CLI_1">set mode read</p><p class="CLI_0">end</p></div><p>Footer</p></body>')
        self.assertNotIn('Ignore',result)
        self.assertNotIn('Footer',result)
        self.assertIn('config example\n    set mode read\nend',result)

    def test_folder_assets_and_existing_output_protection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'input';source.mkdir()
            (source/'Some Page.HTML').write_text('<h1>Hello</h1>',encoding='utf-8')
            (source/'image.png').write_bytes(b'example asset')
            out=root/'output'
            self.assertEqual(convert_path(source,out,copy_assets=True),1)
            self.assertTrue((out/'Some-Page.md').is_file())
            self.assertEqual((out/'image.png').read_bytes(),b'example asset')
            with self.assertRaisesRegex(ValueError,'already exists'):
                convert_path(source,out)

    def test_collisions_and_overlap_fail_without_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'input';source.mkdir()
            for name in ['My Page.htm','My-Page.html']:
                (source/name).write_text('<h1>Hello</h1>')
            with self.assertRaisesRegex(ValueError,'collision'):
                convert_path(source,root/'output')
            self.assertFalse((root/'output').exists())
            with self.assertRaisesRegex(ValueError,'overlap'):
                convert_path(source,source/'output')

    def test_invalid_encoding_leaves_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'input.html';source.write_bytes(b'\xff')
            with self.assertRaises(UnicodeError):
                convert_path(source,root/'output.md')
            self.assertFalse((root/'output.md').exists())

if __name__=='__main__':
    unittest.main()
