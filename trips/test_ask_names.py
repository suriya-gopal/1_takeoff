"""Ask answers are flagged when they mention a name that the guide passages do not."""

from django.test import SimpleTestCase

from .ai import ask

KNOWN = "Rome, Italy: Trastevere has cheap trattorias. Try carbonara near Campo de' Fiori. Where should I eat?"


class UnsupportedNameTests(SimpleTestCase):
    def names(self, reply):
        return ask.unsupported_names(reply, KNOWN)

    def test_a_name_missing_from_the_sources_is_flagged(self):
        self.assertEqual(self.names("You could eat at Sukiyabashi Jiro in the evening."), ["Sukiyabashi Jiro"])

    def test_names_in_the_sources_are_not_flagged(self):
        self.assertEqual(self.names("Head to Trastevere, or to Campo de' Fiori in Rome."), [])

    def test_ordinary_sentence_openers_are_not_flagged(self):
        self.assertEqual(self.names("Many places are cheap. However, book early. I do not know."), [])

    def test_a_two_word_name_opening_a_sentence_is_flagged(self):
        self.assertEqual(self.names("Roscioli Salumeria is popular."), ["Roscioli Salumeria"])

    def test_possessives_and_repeats(self):
        self.assertEqual(self.names("Rome's food is good. Visit Testaccio, then Testaccio again."), ["Testaccio"])

    def test_a_leading_article_is_not_part_of_the_name(self):
        self.assertEqual(self.names("The Trastevere area is lively. The Pantheon is close."), ["Pantheon"])

    def test_dotted_initials_are_not_a_name(self):
        self.assertEqual(self.names("You can walk around Washington D.C. and the U.S. capital."), ["Washington"])
        self.assertEqual(self.names("Walk in Rome, D.C. style."), [])
