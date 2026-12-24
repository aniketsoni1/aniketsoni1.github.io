"""Offline publishing checks. Never calls a provider or publishes a post.

Run: python -m unittest discover -s tests -v
"""
from contextlib import ExitStack
from datetime import date, datetime, timezone
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import generate_post
import generate_perspective
import validate_post
import validate_perspective
from disclosures import DAILY_DISCLAIMER, WEEKLY_DISCLAIMER
from schemas import NewsItem, SourceType

TODAY = date(2026, 12, 20)


class PublishingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.posts = self.root / '_posts'
        self.posts.mkdir()
        self.runs = self.root / 'run'
        self.runs.mkdir()

    def daily(self, count=3, edition='standard', disclaimer=DAILY_DISCLAIMER, extra='', duplicate=False):
        urls = ['https://example.org/story-' + str(0 if duplicate else i) for i in range(count)]
        text = ('---\nlayout: post\ntitle: The Daily Tech Signal\n'
                'author: Aniket Abhishek Soni\ndate: 2026-12-20\n'
                'categories: [Technology]\nedition: ' + edition + '\n---\n' + disclaimer + '\n' + extra + '\n' +
                '\n'.join('Source: [Example](' + u + ')' for u in urls))
        p = self.posts / 'daily.md'
        p.write_text(text)
        return p

    def gate(self, module, post, dead=()):
        with patch.object(module, '_find_post', return_value=post), \
             patch.object(module, 'run_dir', return_value=self.runs), \
             patch.object(module, 'validate_urls', side_effect=lambda urls: {u: u not in dead for u in urls}):
            return module.main()

    def test_daily_three_distinct_sources_pass(self):
        self.assertEqual(self.gate(validate_post, self.daily()), 0)

    def test_daily_missing_disclaimer_is_rejected(self):
        self.assertNotEqual(self.gate(validate_post, self.daily(disclaimer='')), 0)

    def test_daily_legacy_review_claim_is_rejected(self):
        self.assertNotEqual(self.gate(validate_post, self.daily(extra='Three source-reviewed stories.')), 0)

    def test_old_validation_disclosure_does_not_satisfy_current_gate(self):
        legacy = "This daily brief is AI-assisted and automatically validated for public technology awareness."
        self.assertNotEqual(self.gate(validate_post, self.daily(disclaimer=legacy)), 0)

    def test_public_disclosures_describe_checks_and_their_limits(self):
        for text in (DAILY_DISCLAIMER, WEEKLY_DISCLAIMER):
            self.assertIn("automated publishing checks", text)
            self.assertIn("do not establish factual accuracy", text)
            self.assertNotIn("automatically validated", text)

    def test_daily_broken_news_source_is_rejected(self):
        self.assertNotEqual(self.gate(validate_post, self.daily(), dead={'https://example.org/story-1'}), 0)

    def test_daily_broken_reference_is_a_warning(self):
        self.assertEqual(self.gate(validate_post, self.daily(extra='[Event](https://example.org/event)'), dead={'https://example.org/event'}), 0)

    def test_daily_duplicate_source_links_cannot_meet_minimum(self):
        self.assertNotEqual(self.gate(validate_post, self.daily(duplicate=True)), 0)

    def test_daily_body_text_cannot_waive_standard_minimum(self):
        self.assertNotEqual(self.gate(validate_post, self.daily(count=1, extra='Short Signal edition')), 0)

    def test_daily_unknown_edition_is_rejected(self):
        self.assertNotEqual(self.gate(validate_post, self.daily(edition='unexpected')), 0)

    def test_daily_declared_short_edition_can_have_no_news(self):
        self.assertEqual(self.gate(validate_post, self.daily(count=0, edition='short_signal')), 0)

    def test_daily_unresolved_template_markup_is_rejected(self):
        self.assertNotEqual(self.gate(validate_post, self.daily(extra='{{ unresolved }}')), 0)

    def render_daily(self, count):
        items = [NewsItem(title='Example engineering story ' + str(i), summary='A stable description for an offline rendering fixture.',
                          source_name='Example', source_url='https://example.org/story-' + str(i),
                          published_at=datetime(2026, 12, 19, tzinfo=timezone.utc), category='Engineering', tags=['Data'],
                          confidence_score=.9, importance_score=.8, source_type=SourceType.OFFICIAL_BLOG)
                 for i in range(count)]
        with ExitStack() as stack:
            for name, value in (('POSTS_DIR', self.posts), ('ny_today', lambda: TODAY), ('run_dir', lambda *a, **kw: self.runs),
                                ('_load_news', lambda *a: items), ('_load_events', lambda *a: ([], 0)),
                                ('_load_history', lambda *a: (None, 0)), ('_select_stories', lambda *a: (items, count, 0))):
                stack.enter_context(patch.object(generate_post, name, value))
            stack.enter_context(patch.object(generate_post.ai, 'get_provider', return_value=None))
            self.assertEqual(generate_post.main(), 0)
        return self.posts / '2026-12-20-daily-tech-signal.md'

    def test_daily_generator_and_gate_agree(self):
        p = self.render_daily(3)
        text = p.read_text()
        self.assertIn(DAILY_DISCLAIMER, text)
        self.assertNotIn('source-reviewed', text)
        self.assertNotIn('automatically validated', text)
        self.assertIn('automated publishing checks', text)
        self.assertEqual(self.gate(validate_post, p), 0)

    def test_optional_artwork_retains_actual_dimensions_and_alt(self):
        import yaml
        import html
        image = self.root / 'assets/img/signal/fixture.png'
        image.parent.mkdir(parents=True)
        image.write_bytes((Path(__file__).resolve().parents[1] / 'assets/img/optimized/github-icon.png').read_bytes())
        (self.runs / 'hero_image.json').write_text(json.dumps({
            'path': '/assets/img/signal/fixture.png', 'provider': 'offline fixture',
            'alt': 'A descriptive "quoted" alternative'}))
        p = self.render_daily(3)
        metadata = yaml.safe_load(p.read_text().split('---')[1])
        self.assertEqual(metadata['image']['width'], 64)
        self.assertEqual(metadata['image']['height'], 64)
        self.assertEqual(html.unescape(metadata['image']['alt']), 'A descriptive "quoted" alternative')
        self.assertNotIn('disclosure_clarified', metadata)

    def test_short_generator_avoids_fact_verification_claim(self):
        p = self.render_daily(0)
        self.assertNotIn('No unverified news', p.read_text())
        self.assertIn('automated source and link checks', p.read_text())
        self.assertEqual(self.gate(validate_post, p), 0)

    def render_weekly(self):
        payload = {'theme': 'Data engineering', 'related_themes': ['Cloud'], 'week_label': 'December 14, 2026',
                   'stories_reviewed': 3, 'runs_used': ['2026-12-19'], 'sources_count': 2,
                   'tag_counts': [{'tag': 'Data', 'count': 3}],
                   'citations': [{'title': 'Example engineering ' + str(i), 'url': 'https://example.org/weekly-' + str(i),
                                  'source_name': 'Example ' + str(i), 'date': '2026-12-19'} for i in range(2)]}
        (self.runs / 'perspective_week_payload.json').write_text(json.dumps(payload))
        with patch.object(generate_perspective, 'POSTS_DIR', self.posts), \
             patch.object(generate_perspective, 'ny_today', return_value=TODAY), \
             patch.object(generate_perspective, 'run_dir', return_value=self.runs), \
             patch.object(generate_perspective.ai, 'get_provider', return_value=None):
            self.assertEqual(generate_perspective.main(), 0)
        return self.posts / '2026-12-20-signal-perspective.md'

    def test_weekly_generator_and_gate_agree(self):
        p = self.render_weekly()
        self.assertIn(WEEKLY_DISCLAIMER, p.read_text())
        self.assertNotIn('source-reviewed', p.read_text())
        self.assertNotIn('automatically validated', p.read_text())
        self.assertEqual(self.gate(validate_perspective, p), 0)

    def test_weekly_missing_disclaimer_is_rejected(self):
        p = self.render_weekly();p.write_text(p.read_text().replace(WEEKLY_DISCLAIMER, ''))
        self.assertNotEqual(self.gate(validate_perspective, p), 0)

    def test_weekly_broken_citation_cannot_meet_minimum(self):
        self.assertNotEqual(self.gate(validate_perspective, self.render_weekly(), dead={'https://example.org/weekly-1'}), 0)


if __name__ == '__main__':
    unittest.main()
