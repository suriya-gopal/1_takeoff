"""
The cities TakeOff offers: name, country, airport code, time zone, rough cost of a day per person in US dollars.

Daily costs are the team's rough estimates for budgeting, not published figures. Each city also needs a section
in trips/ai/knowledge/destination_guides.md (a test checks this).
"""

DESTINATIONS = [
    ("Chicago", "United States", "ORD", "America/Chicago", "170.00"),
    ("New York", "United States", "JFK", "America/New_York", "220.00"),
    ("Rome", "Italy", "FCO", "Europe/Rome", "125.00"),
    ("Florence", "Italy", "FLR", "Europe/Rome", "115.00"),
    ("Venice", "Italy", "VCE", "Europe/Rome", "150.00"),
    ("Milan", "Italy", "MXP", "Europe/Rome", "140.00"),
    ("Kyoto", "Japan", "", "Asia/Tokyo", "130.00"),
    ("Tokyo", "Japan", "HND", "Asia/Tokyo", "160.00"),
    ("Osaka", "Japan", "KIX", "Asia/Tokyo", "120.00"),
    ("Lisbon", "Portugal", "LIS", "Europe/Lisbon", "95.00"),
    ("Porto", "Portugal", "OPO", "Europe/Lisbon", "85.00"),
    ("Reykjavik", "Iceland", "KEF", "Atlantic/Reykjavik", "210.00"),
    ("Washington DC", "United States", "DCA", "America/New_York", "190.00"),
    ("Boston", "United States", "BOS", "America/New_York", "200.00"),
    ("San Francisco", "United States", "SFO", "America/Los_Angeles", "220.00"),
    ("Seattle", "United States", "SEA", "America/Los_Angeles", "180.00"),
    ("Los Angeles", "United States", "LAX", "America/Los_Angeles", "190.00"),
    ("San Diego", "United States", "SAN", "America/Los_Angeles", "170.00"),
    ("Las Vegas", "United States", "LAS", "America/Los_Angeles", "160.00"),
    ("Portland", "United States", "PDX", "America/Los_Angeles", "150.00"),
    ("Denver", "United States", "DEN", "America/Denver", "150.00"),
    ("Austin", "United States", "AUS", "America/Chicago", "150.00"),
    ("New Orleans", "United States", "MSY", "America/Chicago", "150.00"),
    ("Miami", "United States", "MIA", "America/New_York", "190.00"),
    ("Orlando", "United States", "MCO", "America/New_York", "170.00"),
    ("Nashville", "United States", "BNA", "America/Chicago", "160.00"),
    ("Atlanta", "United States", "ATL", "America/New_York", "140.00"),
    ("Philadelphia", "United States", "PHL", "America/New_York", "150.00"),
    ("Honolulu", "United States", "HNL", "Pacific/Honolulu", "230.00"),
    ("Phoenix", "United States", "PHX", "America/Phoenix", "140.00"),
    ("Salt Lake City", "United States", "SLC", "America/Denver", "130.00"),
    ("San Antonio", "United States", "SAT", "America/Chicago", "120.00"),
    ("Minneapolis", "United States", "MSP", "America/Chicago", "140.00"),
    ("Savannah", "United States", "SAV", "America/New_York", "140.00"),
    ("Charleston", "United States", "CHS", "America/New_York", "160.00"),
    ("Naples", "Italy", "NAP", "Europe/Rome", "95.00"),
    ("Bologna", "Italy", "BLQ", "Europe/Rome", "115.00"),
    ("Turin", "Italy", "TRN", "Europe/Rome", "105.00"),
    ("Verona", "Italy", "VRN", "Europe/Rome", "115.00"),
    ("Palermo", "Italy", "PMO", "Europe/Rome", "85.00"),
]
