"""
Places TakeOff can offer by name, per city: for "Swap", and to replace a drafted pick that names something unknown.

Every name must appear in that city's guide (trips/test_places.py checks it), so nothing offered from here is made
up. "sights" are offered for daytime, "areas" for the evening. A leading "the " is part of how the pick reads.
"""

PLACES = {
    "Chicago, United States": (["Millennium Park", "the Art Institute of Chicago", "the Field Museum", "the Shedd Aquarium", "Lincoln Park Zoo", "the Museum of Science and Industry"], ["Navy Pier", "Hyde Park"]),
    "New York, United States": (["Central Park", "the Metropolitan Museum of Art", "the American Museum of Natural History", "the High Line", "the Brooklyn Bridge"], ["Times Square", "Greenwich Village", "DUMBO", "Chelsea"]),
    "Rome, Italy": (["the Colosseum", "the Roman Forum", "the Palatine Hill", "the Vatican Museums", "St. Peter's Basilica", "the Pantheon"], ["the Trevi Fountain", "Trastevere"]),
    "Florence, Italy": (["the Uffizi Gallery", "the Accademia Gallery", "the Pitti Palace", "the Boboli Gardens"], ["Piazzale Michelangelo", "the Ponte Vecchio", "Oltrarno"]),
    "Venice, Italy": (["St. Mark's Basilica", "the Doge's Palace", "Murano", "Burano"], ["the Rialto Bridge", "St. Mark's Square"]),
    "Milan, Italy": (["the Duomo", "Santa Maria delle Grazie", "Lake Como"], ["the Galleria Vittorio Emanuele II", "La Scala"]),
    "Tokyo, Japan": (["Senso-ji", "Meiji Shrine", "Ueno Park", "the Ghibli Museum"], ["Shibuya", "Shinjuku", "Akihabara", "Asakusa"]),
    "Kyoto, Japan": (["Fushimi Inari Taisha", "Kiyomizu-dera", "Kinkaku-ji", "the Arashiyama bamboo grove"], ["Gion"]),
    "Osaka, Japan": (["Osaka Castle", "Universal Studios Japan", "Kuromon Market"], ["Dotonbori", "Shinsekai"]),
    "Lisbon, Portugal": (["São Jorge Castle", "the Jerónimos Monastery", "Belém Tower", "Sintra"], ["Alfama", "Chiado", "Bairro Alto"]),
    "Porto, Portugal": (["São Bento railway station", "Livraria Lello", "the Douro Valley"], ["Ribeira", "Gaia"]),
    "Reykjavik, Iceland": (["Hallgrímskirkja church", "Þingvellir National Park", "Gullfoss waterfall", "the Blue Lagoon"], ["Harpa concert hall"]),
    "Washington DC, United States": (["the National Mall", "the Library of Congress", "the National Gallery of Art", "the National Air and Space Museum", "the Washington Monument", "Mount Vernon"], ["Georgetown", "Dupont Circle", "U Street", "Eastern Market"]),
    "Boston, United States": (["the Freedom Trail", "the Museum of Fine Arts", "the Isabella Stewart Gardner Museum", "the New England Aquarium", "the Museum of Science"], ["the North End", "Back Bay", "Beacon Hill", "Cambridge"]),
    "San Francisco, United States": (["the Golden Gate Bridge", "Golden Gate Park", "the de Young Museum", "the California Academy of Sciences", "Alcatraz"], ["Chinatown", "North Beach", "Fisherman's Wharf", "the Mission"]),
    "Seattle, United States": (["the Space Needle", "Pike Place Market", "the Museum of Pop Culture", "Chihuly Garden and Glass", "the Museum of Flight"], ["Capitol Hill", "Ballard", "Fremont", "Pioneer Square"]),
    "Los Angeles, United States": (["the Getty Center", "the Griffith Observatory", "LACMA", "the La Brea Tar Pits", "the California Science Center"], ["Santa Monica", "Little Tokyo", "Koreatown", "Hollywood"]),
    "San Diego, United States": (["the San Diego Zoo", "Balboa Park", "the USS Midway Museum", "Cabrillo National Monument", "the Birch Aquarium"], ["the Gaslamp Quarter", "Little Italy", "La Jolla", "Old Town"]),
    "Las Vegas, United States": (["Red Rock Canyon", "Hoover Dam", "Valley of Fire State Park", "Mount Charleston"], ["Fremont Street", "the Las Vegas Strip"]),
    "Portland, United States": (["Washington Park", "the Lan Su Chinese Garden", "Forest Park", "the Columbia River Gorge"], ["the Pearl District", "Hawthorne Boulevard", "Alberta Street"]),
    "Denver, United States": (["the Denver Art Museum", "the Museum of Nature and Science", "the Clyfford Still Museum", "the Denver Mint", "Red Rocks"], ["Larimer Square", "Cherry Creek", "LoDo"]),
    "Austin, United States": (["the Texas State Capitol", "the Blanton Museum of Art", "Zilker Park", "Lady Bird Lake"], ["Sixth Street", "South Congress"]),
    "New Orleans, United States": (["St. Louis Cathedral", "the National WWII Museum", "the New Orleans Museum of Art", "the Cabildo", "Audubon Zoo"], ["Frenchmen Street", "the French Quarter", "Magazine Street"]),
    "Miami, United States": (["Everglades and Biscayne national parks", "the Florida Keys"], ["Little Havana", "the Design District", "Coconut Grove", "South Beach"]),
    "Orlando, United States": (["Walt Disney World", "Universal Orlando", "SeaWorld", "Gatorland", "the Orlando Science Center", "Kennedy Space Center"], ["International Drive", "Winter Park", "Disney Springs"]),
    "Nashville, United States": (["the Country Music Hall of Fame", "the National Museum of African American Music", "the Ryman Auditorium", "the Parthenon", "the Hermitage"], ["Lower Broadway", "East Nashville", "Music Row"]),
    "Atlanta, United States": (["the Georgia Aquarium", "World of Coca-Cola", "the Atlanta History Center", "the Fernbank Museum", "Stone Mountain"], ["Little Five Points", "Inman Park", "Buckhead", "the BeltLine"]),
    "Philadelphia, United States": (["Independence Hall", "the Liberty Bell", "the Philadelphia Museum of Art", "the Franklin Institute", "Eastern State Penitentiary"], ["Old City", "South Philly", "Manayunk"]),
    "Honolulu, United States": (["Pearl Harbor", "the Bishop Museum", "Iolani Palace", "Diamond Head", "Hanauma Bay"], ["Waikiki", "Manoa"]),
    "Phoenix, United States": (["the Desert Botanical Garden", "the Heard Museum", "the Musical Instrument Museum", "Camelback Mountain"], ["Roosevelt Row", "Old Town Scottsdale"]),
    "Salt Lake City, United States": (["Temple Square", "the Church History Museum", "the Natural History Museum of Utah", "Liberty Park", "Antelope Island"], ["Sugar House", "The Avenues"]),
    "San Antonio, United States": (["the Alamo", "the San Antonio Missions", "the Tower of the Americas", "the Witte Museum", "the McNay"], ["the River Walk", "King William", "Southtown"]),
    "Minneapolis, United States": (["the Minneapolis Institute of Art", "the Walker Art Center", "the Mill City Museum", "the Chain of Lakes", "the Mall of America"], ["Uptown", "Northeast", "Eat Street"]),
    "Savannah, United States": (["Forsyth Park", "the Telfair Museums", "Bonaventure Cemetery", "the Georgia State Railroad Museum", "Wormsloe"], ["City Market", "Tybee Island"]),
    "Charleston, United States": (["Fort Sumter", "the Charleston Museum", "the International African American Museum", "the South Carolina Aquarium", "the Gibbes Museum", "Middleton Place"], ["King Street", "The Battery"]),
    "Naples, Italy": (["the National Archaeological Museum", "the Sansevero Chapel", "Castel Nuovo", "Castel Sant'Elmo", "Castel dell'Ovo", "Napoli Sotterranea"], ["Spaccanapoli", "Vomero", "Chiaia", "Mergellina"]),
    "Bologna, Italy": (["the Basilica of San Petronio", "the Archiginnasio", "the Archaeological Museum", "the Sanctuary of San Luca"], ["Piazza Maggiore", "the Quadrilatero", "Via del Pratello"]),
    "Turin, Italy": (["the Egyptian Museum", "the Royal Palace", "Palazzo Madama", "the Mole Antonelliana", "the Venaria Reale"], ["the Quadrilatero", "San Salvario", "Piazza Vittorio Veneto"]),
    "Verona, Italy": (["the Roman Arena", "Juliet's House", "Castelvecchio", "the Lamberti Tower", "Sant'Anastasia", "Castel San Pietro"], ["Piazza Bra", "Piazza delle Erbe", "Via Mazzini"]),
    "Palermo, Italy": (["the Norman Palace", "San Giovanni degli Eremiti", "the Capuchin Catacombs", "the Zisa palace", "the Botanical Garden", "Monreale Cathedral"], ["Ballaro", "Mondello"]),
}
