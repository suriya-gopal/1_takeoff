"""Ask only says what the guides back up; when they do not, it says so."""

from django.test import SimpleTestCase

from .ai import ask

GUIDE = ("Rome, Italy: Trastevere has cheap trattorias. The Colosseum should be booked ahead. A day costs about "
         "125 dollars. Allow two hours for the Vatican Museums.")


class GroundedSentenceTests(SimpleTestCase):
    def keep(self, reply, question="What should I do in Rome?"):
        return ask.grounded(reply, f"{GUIDE} {question} Rome, Italy")

    def test_a_backed_up_answer_is_kept_whole(self):
        reply = "Book the Colosseum ahead. Trastevere has cheap trattorias."
        self.assertEqual(self.keep(reply), (reply, []))

    def test_a_sentence_with_an_invented_name_is_removed(self):
        kept, removed = self.keep("Book the Colosseum ahead. Eat at Sushi Saito tonight.")
        self.assertEqual(kept, "Book the Colosseum ahead.")
        self.assertEqual(removed, ["Sushi Saito"])

    def test_a_sentence_with_an_invented_number_is_removed(self):
        self.assertEqual(self.keep("A day costs about 999 dollars."), ("", ["999"]))

    def test_sentences_that_point_back_at_removed_ones_go_too(self):
        kept, _ = self.keep("Consider visiting Sushi Saito. It offers great food. Both places are memorable.")
        self.assertEqual(kept, "")

    def test_a_number_written_as_a_word_in_the_guide_counts(self):
        reply = "Allow 2 hours for the Vatican Museums."
        self.assertEqual(self.keep(reply)[0], reply)


class QuestionNameTests(SimpleTestCase):
    def test_names_the_guide_never_mentions(self):
        self.assertEqual(ask.unknown_in_question("Is Sushi Saito good?", GUIDE), ["Sushi Saito"])
        self.assertEqual(ask.unknown_in_question("Should we book the Colosseum?", GUIDE), [])

    def test_months_and_days_are_not_names(self):
        self.assertEqual(ask.unknown_in_question("Is the Colosseum busy on Sunday in July?", GUIDE), [])


class QuestionOpenerTests(SimpleTestCase):
    def test_question_words_are_not_part_of_a_name(self):
        guide = "Venice floods in autumn. The Colosseum is in Rome."
        for question in ("Will Venice flood?", "Does Venice flood?", "How is Venice?", "Could Venice flood?",
                         "Are Venice floods bad?"):
            self.assertEqual(ask.unknown_in_question(question, guide), [], question)


class FirstSentenceTests(SimpleTestCase):
    def test_if_the_main_sentence_goes_the_whole_reply_goes(self):
        reply = "Flooding peaks from Octember to Smarch. In November, these tides subside."
        self.assertEqual(ask.grounded(reply, "Venice floods from autumn. November.")[0], "")


class NotCoveredMessageTests(SimpleTestCase):
    def test_the_message_says_whether_the_passages_are_there_to_read(self):
        from .ai.views import ask_message
        dropped = ask_message({"status": "not_covered", "sources": [{"id": "kyoto-1.1"}]})
        self.assertIn("read the guide passages below", dropped)
        self.assertIn("do not answer that", ask_message({"status": "not_covered", "sources": []}))
        self.assertEqual(ask_message(None), "")
