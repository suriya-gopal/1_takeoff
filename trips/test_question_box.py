from django.test import SimpleTestCase

from trips.ai.views import AskForm


class QuestionBoxTests(SimpleTestCase):
    def test_the_question_box_can_show_a_long_question(self):
        html = str(AskForm()["question"])
        self.assertIn("<textarea", html)
        self.assertIn('rows="2"', html)
        self.assertIn("data-grow", html)
