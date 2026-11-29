"""One sentence can hold a true clause and a false one. The true clause before the false one is kept."""

from django.test import SimpleTestCase

from .ai import ask

GUIDE = ("Kyoto has no airport of its own. Travelers usually fly into Kansai International Airport (KIX) near Osaka "
         "and take the JR Haruka limited express, which reaches Kyoto Station in about 75 minutes. Kyoto, Japan")


class ClauseTests(SimpleTestCase):
    def test_the_true_first_clause_survives_a_false_second_one(self):
        reply = ("Travelers can either fly into Kansai International Airport (KIX) and take the JR Haruka limited "
                 "express to Kyoto Station, or they can take a train from Osaka's Itami Airport to Kyoto Station.")
        kept, removed = ask.grounded(reply, GUIDE)
        self.assertEqual(kept, "Travelers can fly into Kansai International Airport (KIX) and take the JR Haruka "
                               "limited express to Kyoto Station.")
        self.assertEqual(removed, ["Osaka's Itami Airport"])

    def test_a_false_first_clause_still_drops_the_sentence(self):
        reply = "Travelers fly into Itami Airport and take a limited express to Kyoto Station, or they can fly into KIX."
        self.assertEqual(ask.grounded(reply, GUIDE)[0], "")

    def test_a_single_false_claim_is_not_cut_down_to_half_a_claim(self):
        # No second independent clause: the unknown name is the claim itself.
        reply = "A cheap way to reach Kyoto Station from the airport is the Unlimited Ride Pass, which costs little."
        self.assertEqual(ask.grounded(reply, GUIDE)[0], "")

    def test_a_follow_on_that_points_at_the_cut_part_is_dropped(self):
        reply = ("Travelers can fly into Kansai International Airport (KIX) and take the JR Haruka limited express, "
                 "or they can use Itami Airport. This takes longer.")
        self.assertNotIn("longer", ask.grounded(reply, GUIDE)[0])
