"""
Test suite for bin/translate-html

This test suite validates the HTML translation processor that extracts
translatable strings from Jinja2 templates and rewrites them to use gettext().
"""

import importlib.util
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

# Import the translate-html module, using importlib to handle the hyphenated name
translate_html_path = Path(__file__).parent.parent.parent / "bin" / "translate-html"
spec = importlib.util.spec_from_loader("translate_html", SourceFileLoader("translate_html", str(translate_html_path)))
if spec is None:
    raise ImportError(f"Could not create spec for translate-html from {translate_html_path}")
translate_html = importlib.util.module_from_spec(spec)
sys.modules["translate_html"] = translate_html
spec.loader.exec_module(translate_html)


class TestBasicTranslation:
    """Tests for basic t-msgid translation functionality."""

    def test_simple_text_translation(self):
        """Test translating a simple text block."""
        html = '<p t-msgid="hello">Hello World</p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert "{{ gettext('hello') }}" in result
        assert len(messages) == 1
        assert messages[0].id == "hello"
        assert messages[0].string == "Hello World"

    def test_nested_html_tags(self):
        """Test translation with nested HTML tags."""
        html = '<p t-msgid="welcome">Welcome to <strong>our site</strong>!</p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert "{{ gettext('welcome') }}" in result
        assert messages[0].string == "Welcome to <strong>our site</strong>!"

    def test_nested_same_name_tag(self):
        """A nested element sharing the block's tag name must not close the block early."""
        html = '<div t-msgid="n1">outer <div>inner</div> end</div>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert messages[0].string == "outer <div>inner</div> end"
        assert result.strip() == "<div>{{ gettext('n1') }}</div>"

    def test_multiple_translation_blocks(self):
        """Test multiple t-msgid blocks in the same document."""
        html = """
            <p t-msgid="hello">Hello</p>
            <p t-msgid="goodbye">Goodbye</p>
        """
        result, messages = translate_html.translate_jinja_template(None, html)

        assert len(messages) == 2
        msg_ids = {msg.id for msg in messages}
        assert "hello" in msg_ids
        assert "goodbye" in msg_ids

    def test_percent_sign_escaping(self):
        """Test that percent signs are not escaped in translation strings."""
        html = '<p t-msgid="percent">This is 100% correct</p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        # Percent signs should be doubled in the translation string
        assert messages[0].string == "This is 100% correct"

    def test_curly_bracket_escaping(self):
        """Test that curly brackets are escaped in translation strings."""
        html = '<p t-msgid="percent">This is {key}</p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        # Percent signs should be doubled in the translation string
        assert messages[0].string == "This is {{key}}"

    def test_lt_gt_escaping(self):
        """Test that < and > signs are properly escaped in translation strings."""
        html = '<p t-msgid="angles">Use &lt; and &gt; to compare</p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        # < and > should be escaped as &lt; and &gt; in the translation string
        assert messages[0].string == "Use &lt; and &gt; to compare"

    def test_nonkeyed_nested_tag_attribute_escaping(self):
        """Non-keyed nested-tag attribute values are escaped: % is doubled and quotes don't break the msgstr."""
        html = "<p t-msgid=\"m\">A <span data-pct=\"100%\" title='say &quot;hi&quot;'>x</span> b</p>"
        result, messages = translate_html.translate_jinja_template(None, html)
        msgstr = messages[0].string

        # % must be doubled so the msgstr stays a valid Python %-format template (gettext substitutes with %).
        assert "100%%" in msgstr
        rendered = msgstr % {}  # must not raise ValueError
        assert 'data-pct="100%"' in rendered
        # The double-quote in the value must not terminate the attribute and corrupt the markup.
        assert 'say "hi"' in rendered


class TestLinkPlaceholders:
    """Tests for automatic link placeholder generation."""

    def test_simple_link(self):
        """Test auto-generated placeholder for a simple link."""
        html = '<p t-msgid="msg">Visit <a href="/blog">our blog</a></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert messages[0].string == "Visit <a {blog}>our blog</a>"
        assert "blog=" in result
        assert '"href": "/blog"' in result

    def test_external_link_security(self):
        """Test that external links get security attributes."""
        html = '<p t-msgid="msg">Visit <a href="https://example.com">example</a></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        # External links should automatically get security attributes
        assert '"rel": "noopener noreferrer nofollow"' in result
        assert '"target": "_blank"' in result

    def test_protocol_relative_link_security(self):
        """Protocol-relative external links (//host/...) also get security attributes."""
        html = '<p t-msgid="msg">Visit <a href="//example.com/page">example</a></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert '"rel": "noopener noreferrer nofollow"' in result
        assert '"target": "_blank"' in result

    def test_wikipedia_link_naming(self):
        """Test that Wikipedia links get descriptive placeholder names."""
        html = '<p t-msgid="msg">See <a href="https://en.wikipedia.org/wiki/Python_(programming_language)">Wikipedia</a></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        # Should create a readable key from the Wikipedia article title (slugified with underscores)
        assert "wikipedia_python_programming_language=" in result

    def test_github_link_naming(self):
        """Test that GitHub links get descriptive placeholder names."""
        html = '<p t-msgid="msg">See <a href="https://github.com/anthropics/anthropic-sdk-python">our SDK</a></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        # Should include org and repo in the key
        assert "github_anthropics_anthropic_sdk_python=" in result

    def test_github_subdomain_link_naming(self):
        """A github.com subdomain is classified as github and still gets the org/repo path title."""
        html = '<p t-msgid="msg">See <a href="https://www.github.com/anthropics/claude">repo</a></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        # The path-title dispatch uses the same classification as the domain block.
        assert "github_anthropics_claude=" in result

    def test_bare_wikipedia_link_naming(self):
        """A bare wikipedia.org host (no language subdomain) is classified as wikipedia and gets the article title."""
        html = '<p t-msgid="msg">See <a href="https://wikipedia.org/wiki/Python">wiki</a></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert "wikipedia_python=" in result

    def test_duplicate_link_reuse(self):
        """Test that identical links reuse the same placeholder."""
        html = """
            <p t-msgid="msg">
                Visit <a href="/blog">our blog</a> or read <a href="/blog">the blog</a>
            </p>
        """
        result, messages = translate_html.translate_jinja_template(None, html)

        # Should only define the placeholder once
        assert result.count("blog=") == 1


class TestManualPlaceholders:
    """Tests for manually-specified placeholders using t-key."""

    def test_manual_key_attribute(self):
        """Test using t-key to specify a custom placeholder name."""
        html = '<p t-msgid="msg">Click <a href="/page" t-key="my_link">here</a></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert messages[0].string == "Click <a {my_link}>here</a>"
        assert "my_link=" in result

    def test_manual_key_on_other_tags(self):
        """Test using t-key on non-link tags."""
        html = '<p t-msgid="msg">Hello <span class="name" t-key="user_name">User</span></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert messages[0].string == "Hello <span {user_name}>User</span>"
        assert "user_name=" in result

    def test_manual_key_invalid_identifier_raises(self):
        """A t-key that isn't a valid identifier must raise, not emit an invalid gettext kwarg."""
        html = '<p t-msgid="msg">Click <a href="/page" t-key="foo-bar">here</a></p>'
        with pytest.raises(ValueError, match="not a valid identifier"):
            translate_html.translate_jinja_template(None, html)


class TestJinjaExpressions:
    """Tests for t-expr tags with Jinja expressions."""

    def test_simple_expression(self):
        """Test embedding a simple Jinja expression."""
        html = '<p t-msgid="msg">Hello <t-expr t-key="name">{{ user.name }}</t-expr>!</p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert messages[0].string == "Hello {name}!"
        assert "name=(user.name)" in result

    def test_complex_expression(self):
        """Test embedding a complex Jinja expression with filters."""
        html = '<p t-msgid="msg">Count: <t-expr t-key="count">{{ items | length }}</t-expr></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert messages[0].string == "Count: {count}"
        assert "count=(items | length)" in result

    def test_expression_missing_key(self):
        """Test that t-expr without t-key raises an error."""
        html = '<p t-msgid="msg"><t-expr>{{ value }}</t-expr></p>'

        with pytest.raises(ValueError, match="missing 't-key' attribute"):
            translate_html.translate_jinja_template(None, html)

    def test_nested_expression_raises(self):
        """A nested <t-expr> must raise rather than silently clobbering the outer key."""
        html = '<p t-msgid="msg"><t-expr t-key="a"><t-expr t-key="b">30</t-expr></t-expr></p>'

        with pytest.raises(ValueError, match="cannot be nested"):
            translate_html.translate_jinja_template(None, html)

    def test_expression_invalid_key_raises(self):
        """A t-expr t-key that isn't a valid identifier must raise."""
        html = '<p t-msgid="msg"><t-expr t-key="foo-bar">{{ value }}</t-expr></p>'

        with pytest.raises(ValueError, match="not a valid identifier"):
            translate_html.translate_jinja_template(None, html)

    def test_expression_with_literal_number(self):
        """Test t-expr with a literal number."""
        html = '<p t-msgid="msg">You have <t-expr t-key="count">30</t-expr> messages</p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert messages[0].string == "You have {count} messages"
        assert "count=(30)" in result

    def test_expression_with_literal_string(self):
        """Test t-expr with a literal string value."""
        html = '<p t-msgid="msg">Hello <t-expr t-key="name">\'World\'</t-expr>!</p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert messages[0].string == "Hello {name}!"
        assert "name=('World')" in result

    def test_expression_with_literal_boolean(self):
        """Test t-expr with a literal boolean."""
        html = '<p t-msgid="msg">Active: <t-expr t-key="status">True</t-expr></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert messages[0].string == "Active: {status}"
        assert "status=(True)" in result

    def test_expression_with_empty_content(self):
        """Test that empty t-expr raises an error."""
        html = '<p t-msgid="msg"><t-expr t-key="foo"></t-expr></p>'

        with pytest.raises(ValueError, match="cannot be empty"):
            translate_html.translate_jinja_template(None, html)

    def test_expression_with_html_comment(self):
        """Test that t-expr with HTML comment (non-Jinja) raises an error."""
        html = '<p t-msgid="msg"><t-expr t-key="foo"><!-- comment --></t-expr></p>'

        with pytest.raises(ValueError, match="contains a Jinja comment or tag"):
            translate_html.translate_jinja_template(None, html)


class TestIncludeTags:
    """Tests for t-include file inclusion."""

    def test_include_file(self):
        """Test including content from another file."""
        with TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)

            # Create a file to include
            include_file = tmpdir / "snippet.txt"
            include_file.write_text("This is included content")

            # Create the main template
            template_file = tmpdir / "template.html"
            html = '<p>Start <t-include t-file="snippet.txt" /> End</p>'

            result, messages = translate_html.translate_jinja_template(template_file, html)

            assert "This is included content" in result

    def test_include_missing_file_attribute(self):
        """Test that t-include without t-file raises an error."""
        with TemporaryDirectory() as tmpdir:
            template_file = Path(tmpdir) / "template.html"
            html = "<p><t-include /></p>"

            with pytest.raises(ValueError, match="must have a non-empty 't-file' attribute"):
                translate_html.translate_jinja_template(template_file, html)

    def test_include_nonexistent_file(self):
        """Test that including a non-existent file raises an error."""
        with TemporaryDirectory() as tmpdir:
            template_file = Path(tmpdir) / "template.html"
            html = '<p><t-include t-file="nonexistent.txt" /></p>'

            with pytest.raises(ValueError, match="Invalid or non-existent path"):
                translate_html.translate_jinja_template(template_file, html)

    def test_include_path_traversal_blocked(self):
        """Test that path traversal attempts are blocked."""
        with TemporaryDirectory() as tmpdir:
            template_file = Path(tmpdir) / "template.html"
            html = '<p><t-include t-file="../../../etc/passwd" /></p>'

            with pytest.raises(ValueError, match="Invalid or non-existent path|outside the allowed directory"):
                translate_html.translate_jinja_template(template_file, html)

    def test_include_without_file_path(self):
        """Test that t-include requires a file path context."""
        html = '<p><t-include t-file="snippet.txt" /></p>'

        with pytest.raises(ValueError, match="can only be used when a file path is provided"):
            translate_html.translate_jinja_template(None, html)

    def test_include_absolute_path_from_project_root(self):
        """Paths starting with / resolve from the nearest pyproject.toml ancestor."""
        with TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)

            (tmpdir / "pyproject.toml").write_text("")
            (tmpdir / "assets" / "static").mkdir(parents=True)
            (tmpdir / "assets" / "static" / "data.txt").write_text("root-level content")

            (tmpdir / "app" / "templates").mkdir(parents=True)
            template_file = tmpdir / "app" / "templates" / "page.html"

            html = '<p><t-include t-file="/assets/static/data.txt" /></p>'
            result, _ = translate_html.translate_jinja_template(template_file, html)
            assert "root-level content" in result

    def test_include_absolute_path_traversal_blocked(self):
        """Absolute paths can't escape the project root via ../."""
        with TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            (tmpdir / "pyproject.toml").write_text("")
            (tmpdir / "sub").mkdir()
            template_file = tmpdir / "sub" / "template.html"

            html = '<p><t-include t-file="/../../../etc/passwd" /></p>'
            with pytest.raises(ValueError):
                translate_html.translate_jinja_template(template_file, html)

    def test_include_absolute_path_no_pyproject(self):
        """Absolute paths raise FileNotFoundError when no pyproject.toml exists."""
        with TemporaryDirectory() as tmpdir:
            template_file = Path(tmpdir) / "template.html"
            html = '<p><t-include t-file="/some/file.txt" /></p>'

            with pytest.raises(FileNotFoundError, match="No pyproject.toml found"):
                translate_html.translate_jinja_template(template_file, html)


class TestTranslatableAttribute:
    """Tests for the translatable attribute (render as-is, don't translate)."""

    def test_translatable_child(self):
        """Test that elements with translatable attribute are rendered directly."""
        html = """
            <p t-msgid="msg">
                Click here:
                <a href="/page" translatable>{{ dynamic_link_text }}</a>
            </p>
        """
        result, messages = translate_html.translate_jinja_template(None, html)

        # The translatable element should not be part of the translation string
        assert messages[0].string.strip() == "Click here:"
        # The dynamic Jinja expression should be preserved in the output
        assert "{{ dynamic_link_text }}" in result

    def test_translatable_outside_tmsgid_fails(self):
        """Test that translatable can only be used inside a t-msgid block."""
        html = "<p translatable>This should fail</p>"

        with pytest.raises(ValueError, match="can only be used inside a 't-msgid' block"):
            translate_html.translate_jinja_template(None, html)


class TestErrorCases:
    """Tests for error handling and validation."""

    def test_duplicate_tmsgid_raises_error(self):
        """Test that duplicate t-msgid keys raise an error."""
        html = """
            <p t-msgid="same_key">First</p>
            <p t-msgid="same_key">Second</p>
        """

        with pytest.raises(ValueError, match="Duplicate t-msgid: 'same_key'"):
            translate_html.translate_jinja_template(None, html)

    def test_link_without_href(self):
        """Test that <a> tags inside t-msgid must have href."""
        html = '<p t-msgid="msg">Click <a>here</a></p>'

        with pytest.raises(ValueError, match="must have a non-empty 'href'"):
            translate_html.translate_jinja_template(None, html)

    def test_empty_tmsgid_raises_error(self):
        """An empty t-msgid attribute raises a clear error (not silently keyed off '')."""
        html = '<p t-msgid="">Hello</p>'

        with pytest.raises(ValueError, match="empty t-msgid"):
            translate_html.translate_jinja_template(None, html)

    def test_relative_link_without_path_raises_error(self):
        """A relative <a> href with no path (e.g. a bare fragment) raises a clear error."""
        html = '<p t-msgid="msg">Click <a href="#section">here</a></p>'

        with pytest.raises(ValueError, match="must have a path"):
            translate_html.translate_jinja_template(None, html)

    def test_unknown_placeholder_id_raises_error(self):
        """A placeholder-shaped token with an unknown id must raise, not silently vanish."""
        html = "<p>x<!-- JINJA_PLACEHOLDER=" + "0" * 32 + " -->y</p>"

        with pytest.raises(ValueError, match="placeholder"):
            translate_html.translate_jinja_template(None, html)


class TestJinjaPreservation:
    """Tests for preserving existing Jinja expressions during processing."""

    def test_preserve_jinja_outside_tmsgid(self):
        """Test that Jinja expressions outside t-msgid blocks are preserved."""
        html = """
            <p>{{ some_variable }}</p>
            <p t-msgid="msg">Translatable text</p>
            {% if condition %}
                <p>Conditional content</p>
            {% endif %}
        """
        result, messages = translate_html.translate_jinja_template(None, html)

        assert "{{ some_variable }}" in result
        assert "{% if condition %}" in result
        assert "{% endif %}" in result

    def test_preserve_jinja_comments(self):
        """Test that Jinja comments are preserved."""
        html = """
            {# This is a comment #}
            <p t-msgid="msg">Text</p>
        """
        result, messages = translate_html.translate_jinja_template(None, html)

        assert "{# This is a comment #}" in result


class TestEdgeCases:
    """Tests for edge cases and corner scenarios."""

    def test_empty_tmsgid(self):
        """Test handling of empty t-msgid blocks."""
        html = '<p t-msgid="empty"></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert len(messages) == 1
        assert messages[0].string == ""

    def test_tmsgid_with_apostrophe(self):
        """A t-msgid containing an apostrophe yields a syntactically valid gettext call."""
        import jinja2

        html = "<p t-msgid=\"it's_here\">Hello</p>"
        result, messages = translate_html.translate_jinja_template(None, html)

        assert messages[0].id == "it's_here"
        # The generated template must parse as valid Jinja: the apostrophe must not break the literal.
        jinja2.Environment().parse(result)

    def test_whitespace_handling(self):
        """Test that whitespace is preserved in translation strings."""
        html = '<p t-msgid="spaces">  Multiple   spaces  </p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        # HTML parser normalizes some whitespace, but should preserve intent
        assert messages[0].string.strip() == "Multiple   spaces"

    def test_boolean_attributes(self):
        """Test handling of boolean HTML attributes."""
        html = '<p t-msgid="msg">Play <video loop muted playsinline>video</video></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        # Boolean attributes should be included in the translation string
        assert "loop" in messages[0].string
        assert "muted" in messages[0].string

    def test_self_closing_tags(self):
        """Test handling of self-closing tags within t-msgid."""
        html = '<p t-msgid="msg">Line one<br>Line two</p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert "<br>" in messages[0].string

    def test_nested_tmsgid_not_allowed(self):
        """Test that t-msgid blocks cannot be nested."""
        html = """
            <div t-msgid="outer">
                Outer text
                <p t-msgid="inner">Inner text</p>
            </div>
        """
        # This should process both, but they're separate blocks (inner opens a new context)
        result, messages = translate_html.translate_jinja_template(None, html)

        # Should have two separate messages
        assert len(messages) == 2

    def test_expression_placeholder_and_replacement(self):
        """Test that {{ expressions }} can be used anywhere and are preserved correctly."""

        # the {{ expr }} should be preserved as-is, when used as a tag content
        html = """<p class="mb-4">{{ expr }}</p>"""
        result, messages = translate_html.translate_jinja_template(None, html)
        assert result == html

        # the {{ expr }} should be preserved as-is, when used as an attribute
        html = """<p {{ expr }}>text</p>"""
        result, messages = translate_html.translate_jinja_template(None, html)
        assert result == html

        # the {{ expr }} should be preserved as-is, even when there are other attributes
        html = """<p before="1" {{ expr }} after="3">text</p>"""
        result, messages = translate_html.translate_jinja_template(None, html)
        assert result == html

        # the {{ expr }} should be preserved as-is, even when used inside of an attribute value
        html = """<a href="https://{{ expr }}" target="_blank">{{ expr }}</a>"""
        result, messages = translate_html.translate_jinja_template(None, html)
        assert result == html

    def test_tag_level_jinja_containing_gt(self):
        """Multiple tag-level Jinja fragments, including one with '>', must survive intact."""
        html = "<input {% if a > b %}checked{% endif %}>"
        result, messages = translate_html.translate_jinja_template(None, html)

        # Both fragments and the attribute survive, in order, with no leftover placeholder
        # or injected HTML comment.
        assert "{% if a > b %}" in result
        assert "{% endif %}" in result
        assert "checked" in result
        assert result.index("{% if a > b %}") < result.index("checked") < result.index("{% endif %}")
        assert "jinja-placeholder" not in result
        assert "<!--" not in result


class TestOptionTagSpecialHandling:
    """Tests for special handling of <option> tags."""

    def test_option_tag_preprocessing(self):
        """Test that t-msgid inside <option> tags is processed correctly."""
        html = """
            <select>
                <option t-msgid="opt1">Option 1</option>
                <option t-msgid="opt2">Option 2</option>
            </select>
        """
        result, messages = translate_html.translate_jinja_template(None, html)

        # Both options should be translated
        assert len(messages) == 2
        msg_ids = {msg.id for msg in messages}
        assert "opt1" in msg_ids
        assert "opt2" in msg_ids

    def test_duplicate_tmsgid_across_options_raises(self):
        """A t-msgid reused across separate <option> tags must raise, like the top-level path."""
        html = """
            <select>
                <option><span t-msgid="dup">First</span></option>
                <option><span t-msgid="dup">Second</span></option>
            </select>
        """
        with pytest.raises(ValueError, match="Duplicate t-msgid: 'dup'"):
            translate_html.translate_jinja_template(None, html)


class TestPlaceholderTags:
    """Tests for t-placeholder tags that create empty placeholders."""

    def test_simple_placeholder(self):
        """Test a simple t-placeholder creates an empty placeholder."""
        html = '<p t-msgid="msg">Hello world<t-placeholder t-key="label"></t-placeholder></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        # The placeholder should appear in the gettext call with empty value
        assert 'label=""' in result
        # The translation string should NOT contain the placeholder
        assert messages[0].string == "Hello world"

    def test_multiple_placeholders(self):
        """Test multiple t-placeholder tags in the same block."""
        html = """<li t-msgid="page.volunteering.intro.light"><strong>Light volunteering work:</strong> if you can only spare a few hours here and there, there are still plenty of ways you can help out.<t-placeholder t-key="label"></t-placeholder><t-placeholder t-key="bold"></t-placeholder></li>"""
        result, messages = translate_html.translate_jinja_template(None, html)

        # Both placeholders should appear in the gettext call
        assert 'label=""' in result
        assert 'bold=""' in result
        # The translation string should NOT contain the placeholders
        assert messages[0].string == "<strong>Light volunteering work:</strong> if you can only spare a few hours here and there, there are still plenty of ways you can help out."

    def test_placeholder_missing_key(self):
        """Test that t-placeholder without t-key raises an error."""
        html = '<p t-msgid="msg"><t-placeholder></t-placeholder></p>'

        with pytest.raises(ValueError, match="missing 't-key' attribute"):
            translate_html.translate_jinja_template(None, html)

    def test_placeholder_invalid_key_raises(self):
        """A t-placeholder t-key that isn't a valid identifier must raise."""
        html = '<p t-msgid="msg">x<t-placeholder t-key="foo-bar"></t-placeholder></p>'

        with pytest.raises(ValueError, match="not a valid identifier"):
            translate_html.translate_jinja_template(None, html)

    def test_nested_placeholder_raises(self):
        """A nested <t-placeholder> must raise rather than leaving placeholder state inconsistent."""
        html = '<p t-msgid="msg"><t-placeholder t-key="a"><t-placeholder t-key="b"></t-placeholder></t-placeholder></p>'

        with pytest.raises(ValueError, match="cannot be nested"):
            translate_html.translate_jinja_template(None, html)

    def test_placeholder_with_content_ignored(self):
        """Test that content inside t-placeholder is ignored."""
        html = '<p t-msgid="msg">Hello<t-placeholder t-key="foo">this content is ignored</t-placeholder></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        # The placeholder should appear in the gettext call
        assert 'foo=""' in result
        # The translation string should NOT contain the placeholder or its content
        assert messages[0].string == "Hello"
        assert "ignored" not in messages[0].string

    def test_placeholder_combined_with_other_elements(self):
        """Test t-placeholder alongside regular elements with t-key."""
        html = '<p t-msgid="msg">Visit <a href="/blog" t-key="link">our blog</a><t-placeholder t-key="suffix"></t-placeholder></p>'
        result, messages = translate_html.translate_jinja_template(None, html)

        # Both the link and placeholder should appear in the gettext call
        assert "link=" in result
        assert 'suffix=""' in result
        # The translation string should have the link but not the placeholder
        assert messages[0].string == "Visit <a {link}>our blog</a>"


class TestSlugifyUrl:
    """Tests for the slugify_url function."""

    def test_slugify_relative_url(self):
        """Test slugifying a relative URL."""
        from translate_html import slugify_url

        attrs_dict = {}
        result = slugify_url("/about", keypath="test", attrs_dict=attrs_dict)
        assert result == "about"

    def test_slugify_relative_url_trailing_slash(self):
        """A relative URL ending in '/' uses the last non-empty path segment, not an empty key."""
        from translate_html import slugify_url

        result = slugify_url("/some/dir/", keypath="test", attrs_dict={})
        assert result == "dir"

    def test_slugify_with_fragment(self):
        """Test that URL fragments are included in the key."""
        from translate_html import slugify_url

        attrs_dict = {}
        result = slugify_url("/page#section", keypath="test", attrs_dict=attrs_dict)
        assert "section" in result

    def test_slugify_annas_archive_domain(self):
        """Test special handling for annas-archive domains."""
        from translate_html import slugify_url

        attrs_dict = {}
        result = slugify_url("https://annas-archive.org/page", keypath="test", attrs_dict=attrs_dict)
        assert "annas_archive" in result

    def test_slugify_does_not_trust_spoofed_wikipedia_host(self):
        """A hostname like wikipedia.org.evil.com must not be keyed as 'wikipedia'."""
        from translate_html import slugify_url

        result = slugify_url("https://wikipedia.org.evil.com/foo", keypath="test", attrs_dict={})
        assert result == "wikipedia_org_evil"

    def test_slugify_does_not_trust_spoofed_github_host(self):
        """A hostname like github.com.evil.com must not be keyed as 'github'."""
        from translate_html import slugify_url

        result = slugify_url("https://github.com.evil.com/a/b", keypath="test", attrs_dict={})
        assert result == "github_com_evil"

    def test_slugify_does_not_trust_spoofed_gitlab_host(self):
        """A hostname like gitlab.com.evil.com must not be keyed as 'gitlab'."""
        from translate_html import slugify_url

        result = slugify_url("https://gitlab.com.evil.com/a/b", keypath="test", attrs_dict={})
        assert result == "gitlab_com_evil"

    def test_slugify_numeric_prefix(self):
        """Test that numeric-starting keys get 'a_' prefix."""
        from translate_html import slugify_url

        attrs_dict = {}
        # This might generate a key starting with a number
        result = slugify_url("/123", keypath="test", attrs_dict=attrs_dict)
        # Should be a valid Python identifier
        assert result.isidentifier()


class TestScriptAndStylePreservation:
    """Tests that <script> and <style> content is not HTML-escaped."""

    def test_script_arrow_functions(self):
        html = "<script>const f = (x) => x > 0 && x < 10;</script>"
        result, messages = translate_html.translate_jinja_template(None, html)

        assert "=>" in result
        assert "=&gt;" not in result
        assert "&&" in result
        assert "&amp;&amp;" not in result

    def test_script_with_jinja(self):
        html = '<script>const url = "{{ api_url }}";\nconst f = () => fetch(url);</script>'
        result, messages = translate_html.translate_jinja_template(None, html)

        assert "{{ api_url }}" in result
        assert "() => fetch" in result
        assert "=&gt;" not in result

    def test_style_not_escaped(self):
        html = "<style>.a > .b { color: red; }</style>"
        result, messages = translate_html.translate_jinja_template(None, html)

        assert ".a > .b" in result
        assert ".a &gt; .b" not in result

    def test_script_alongside_tmsgid(self):
        html = """
            <p t-msgid="msg">Hello world</p>
            <script>const x = () => 42;</script>
        """
        result, messages = translate_html.translate_jinja_template(None, html)

        assert "{{ gettext('msg') }}" in result
        assert "() => 42" in result
        assert "=&gt;" not in result


class TestOutputFilename:
    """Tests for deriving an output filename from a source filename."""

    def test_j2_extension_becomes_html(self):
        from translate_html import output_filename_for

        assert output_filename_for("page.html.j2") == "page.html"

    def test_non_j2_filename_unchanged(self):
        from translate_html import output_filename_for

        assert output_filename_for("page.html") == "page.html"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
