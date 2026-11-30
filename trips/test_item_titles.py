from django.test import SimpleTestCase

from trips.models import ItineraryItem


class ItemTitleTests(SimpleTestCase):
    def split(self, title):
        item = ItineraryItem(title=title)
        return item.headline

    def test_the_description_is_left_out(self):
        self.assertEqual(self.split("Duomo terraces, with a view"), "Duomo terraces")
        self.assertEqual(self.split("Sears Tower observation deck (reservation required)"), "Sears Tower observation deck")

    def test_visit_and_explore_are_dropped_from_the_name(self):
        self.assertEqual(self.split("Visit the Roman Forum"), "Roman Forum")
        self.assertEqual(self.split("Explore Central Park, including the Loeb Boathouse"), "Central Park")

    def test_a_plain_name_is_unchanged(self):
        self.assertEqual(self.split("Uffizi Gallery"), "Uffizi Gallery")

    def test_an_activity_sentence_shows_only_the_place(self):
        for title, place in [
            ("Strolling through the charming streets of Trastevere, with plenty of food", "Trastevere"),
            ("Enjoying a romantic dinner at La Rosetta, a beautiful restaurant", "La Rosetta"),
            ("Enjoy a delicious meal of Roman pasta classics at a local trattoria in Trastevere, such as Da Enzo", "Trastevere"),
            ("Relax and enjoy the lively atmosphere of Campo de' Fiori and the Piazza Navona area", "Campo de' Fiori"),
            ("Exploring the beautiful Villa Borghese gardens, a peaceful escape", "Villa Borghese"),
            ("Take a stroll through Bryant Park, grab lunch there", "Bryant Park"),
            ("Dinner at Alinea, one of the world's top restaurants", "Alinea"),
            ("Visit the Metropolitan Museum of Art", "Metropolitan Museum of Art"),
            ("Visit St. Peter's Basilica", "St. Peter's Basilica"),
            ("Dinner at a Michelin-starred restaurant like Eleven Madison Park or Carbone", "Eleven Madison Park"),
            ("Explore the Colosseum, Roman Forum and Pantheon, and visit the Vatican Museums", "Colosseum"),
            ("A Broadway show or visit the Top of the Rock Observation Deck for views", "Top of the Rock Observation Deck"),
        ]:
            self.assertEqual(self.split(title), place, title)

    def test_names_that_are_not_sentences_are_kept(self):
        for title in ("Colosseum underground tour", "Train Florence to Rome", "Cicchetti crawl in Cannaregio", "Krishna 14"):
            self.assertEqual(self.split(title), title)

    def test_the_opened_row_adds_the_activity_only_when_it_says_more(self):
        self.assertEqual(ItineraryItem(title="Visit the Roman Forum").activity, "")
        self.assertEqual(ItineraryItem(title="Uffizi Gallery").activity, "")
        self.assertEqual(ItineraryItem(title="Dinner at Alinea").activity, "Dinner at Alinea")
