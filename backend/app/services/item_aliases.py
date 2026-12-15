"""
VoiceBook catalogue aliases.

Maps verified or candidate spoken phrases to inventory codes.
All codes are strings because the database stores inventory_code as VARCHAR.

Candidate variants must be verified against actual owner/customer speech.
"""

ITEM_CODE_ALIASES = {
    # Code 3: Special dabari
    "special dabari": "3",
    "special dabri": "3",
    "special dubri": "3",
    "special dibri": "3",
    "special debri": "3",
    "spl dabari": "3",
    "speshal dabri": "3",
    "peshal dabri": "3",
    "dodda dabari": "3",
    "dodda dabra": "3",
    "big dabari": "3",
    "big dabri": "3",
    "ದೊಡ್ಡ ಡಬರಿ": "3",
    "ದೊಡ್ಡ ಡಬ್ರಿ": "3",
    "ಸ್ಪೆಷಲ್ ಡಬರಿ": "3",
    "ಸ್ಪೆಶಲ್ ಡಬ್ರಿ": "3",

    # Code 4: Medium dabari
    "medium dabari": "4",
    "medium dabri": "4",
    "medium dubri": "4",
    "medium dibri": "4",
    "midium dabri": "4",
    "medum dabari": "4",
    "midyam dabbri": "4",
    "madhyama dabari": "4",
    "med dabri": "4",
    "ಮೀಡಿಯಂ ಡಬರಿ": "4",
    "ಮೀಡಿಯಮ್ ಡಬ್ರಿ": "4",
    "ಮಧ್ಯಮ ಡಬರಿ": "4",

    # Code 31: Aluminium medium dabari
    "aluminium medium dabari": "31",
    "aluminum medium dabari": "31",
    "aluminium medium dabri": "31",
    "aluminum midium dabri": "31",
    "alminium medium dubri": "31",
    "silver medium dabari": "31",
    "alumini dabri": "31",
    "ಅಲ್ಯೂಮಿನಿಯಂ ಮೀಡಿಯಂ ಡಬರಿ": "31",
}

# Generic words that must never independently identify a catalogue item.
AMBIGUOUS_ITEM_WORDS = {
    "dabari", "dabri", "dubri",
    "kolaga", "kolga",
    "jara", "kai", "ole", "mane",
    "tray", "plate", "mat", "chair",
    "table", "kettle", "drum",
    "carpet", "kadai", "kurpi",
    "spatula", "stool", "uttu",
}

# Remove these only as standalone tokens from the beginning/end or
# between quantity and item phrase; never remove substrings.
QUANTITY_WORDS = {
    "ondu", "eradu", "mooru",
    "one", "two", "three",
}

# ---------------------------------------------------------
# Catalogue batch 2: Kolaga and steel utensils
# Candidate spellings are unverified speech variants.
# ---------------------------------------------------------

ITEM_CODE_ALIASES.update({
    # Code 5: Special kolaga
    "special kolaga": "5",
    "special kolga": "5",
    "special kolaga vessel": "5",
    "big kolaga": "5",
    "big kolga": "5",
    "dodda kolaga": "5",

    # Code 6: Medium kolaga
    "medium kolaga": "6",
    "medium kolga": "6",
    "medium kolaga vessel": "6",
    "midium kolaga": "6",
    "madhyama kolaga": "6",

    # Code 10: Steel drum
    "steel drum": "10",
    "steel water drum": "10",

    # Code 11: Steel bucket
    "steel bucket": "11",
    "steel buket": "11",

    # Code 12: Steel basin
    "steel basin": "12",
    "steel wash basin": "12",

    # Code 13: Steel plate (bread/chiroti)
    "steel plate bread": "13",
    "steel bread plate": "13",
    "steel chiroti plate": "13",
    "bread chiroti plate": "13",

    # Code 14: Steel chiroti ladle
    "steel chiroti ladle": "14",
    "chiroti ladle": "14",

    # Code 15: Steel cup (payasa/ice cream)
    "steel payasa cup": "15",
    "steel ice cream cup": "15",
    "payasa cup": "15",

    # Code 16a: Steel ghee mug
    "steel ghee mug": "16a",
    "ghee mug": "16a",

    # Code 16b: Steel jug
    "steel jug": "16b",
    "steel water jug": "16b",

    # Code 18: Steel chafing dish
    "steel chafing dish": "18",
    "chafing dish": "18",

    # Code 19: Rose-water sprinkler / Steel tray
    "rose water sprinkler": "19",
    "rosewater sprinkler": "19",
    "steel serving tray": "19",

    # Code 20: Steel rice serving spoon
    "steel rice serving spoon": "20",
    "rice serving spoon": "20",

    # Code 21: Steel ladle
    "steel ladle": "21",

    # Code 22: Steel kettle
    "steel kettle": "22",

    # Code 23a: Steel teaspoon
    "steel teaspoon": "23a",
    "steel tea spoon": "23a",

    # Code 23b: Bath serving spoon
    "bath serving spoon": "23b",
})


# ---------------------------------------------------------
# Catalogue batch 3: Aluminium utensils and cooking tools
# Candidate variants require real speech verification.
# ---------------------------------------------------------

ITEM_CODE_ALIASES.update({
    # 24: Aluminium handled vessel
    "aluminium handled vessel": "24",
    "aluminum handled vessel": "24",
    "aluminium handle vessel": "24",

    # 25: Aluminium parata tray
    "aluminium parata tray": "25",
    "aluminum parata tray": "25",
    "aluminium wide tray": "25",

    # 26: Aluminium lid plate
    "aluminium lid plate": "26",
    "aluminum lid plate": "26",

    # 27: Aluminium cleaning box
    "aluminium cleaning box": "27",
    "aluminum cleaning box": "27",

    # 28: Aluminium kettle
    "aluminium kettle": "28",
    "aluminum kettle": "28",

    # 29: Aluminium burfi tray
    "aluminium burfi tray": "29",
    "aluminum burfi tray": "29",
    "burfi tray": "29",

    # 30: Aluminium idli box/plate
    "aluminium idli box": "30",
    "aluminum idli box": "30",
    "aluminium idli plate": "30",
    "idli box": "30",

    # 31: Aluminium medium dabari
    "aluminium medium dabari": "31",
    "aluminum medium dabari": "31",

    # 32: Oil frying pan / kadai
    "oil frying pan": "32",
    "oil frying kadai": "32",
    "frying pan": "32",
    "kadai": "32",

    # 33a: Jalebi tawa
    "jalebi tawa": "33a",
    "jalebi tava": "33a",

    # 33b: Rumali pan
    "rumali pan": "33b",
    "rumali roti pan": "33b",

    # 34: Sugar kadai
    "sugar kadai": "34",
    "sugar pan": "34",

    # 35: Kurpi / spatula
    "kurpi": "35",
    "spatula": "35",

    # 36: Mysore pak tray
    "mysore pak tray": "36",
    "mysorepak tray": "36",

    # 37: Sambar sieve
    "sambar sieve": "37",
    "sambar strainer": "37",

    # 38: Laddu ladle
    "laddu ladle": "38",
    "laddu jara": "38",

    # 39: Boondi ladle
    "boondi ladle": "39",
    "boondi jara": "39",

    # 40: Oil ladle
    "oil ladle": "40",
    "oil jara": "40",

    # 41: Hand jara
    "hand jara": "41",

    # 42: Turning spatula
    "turning spatula": "42",
    "turner spatula": "42",

    # 43: Soan papdi set
    "soan papdi set": "43",
    "sohan papdi set": "43",
    "soan papdi making set": "43",
})

# ---------------------------------------------------------
# Catalogue batch 4: Codes 44–61
# ---------------------------------------------------------

ITEM_CODE_ALIASES.update({
    # 44: Crowbar
    "crowbar": "44",
    "iron crowbar": "44",

    # 45: Iron stove
    "iron stove": "45",
    "iron cooking stove": "45",

    # 46: Uttu (confirm pronunciation)
    "uttu": "46",

    # 47: Kai uttu (confirm pronunciation)
    "kai uttu": "47",

    # 48: Gas holige griddle
    "gas holige griddle": "48",
    "holige griddle": "48",
    "holige tawa": "48",
    "griddle": "48",

    # 49: Coconut grater
    "coconut grater": "49",
    "coconut scraper": "49",

    # 50: Vegetable cutting board (ilige mane)
    "vegetable cutting board": "50",
    "vegetable chopping board": "50",
    "ilige mane": "50",

    # 51: Vegetable board
    "vegetable board": "51",
    "vegetable serving board": "51",

    # 52: Rolling pin
    "rolling pin": "52",
    "chapati rolling pin": "52",

    # 53: Pestle (onake)
    "pestle": "53",
    "onake": "53",

    # 54a: Drum
    "drum": "54a",
    "water drum": "54a",

    # 54b: Wash basin
    "wash basin": "54b",
    "washing basin": "54b",

    # 55a: Grinding stone
    "grinding stone": "55a",
    "grind stone": "55a",

    # 55b: Wet grinder
    "wet grinder": "55b",
    "wet grinding machine": "55b",

    # 56a: Single gas stove
    "single gas stove": "56a",
    "gas stove single": "56a",
    "one burner gas stove": "56a",

    # 56b: Double gas stove
    "double gas stove": "56b",
    "gas stove double": "56b",
    "two burner gas stove": "56b",

    # 57: Tandoor stove / Gas light
    "tandoor stove": "57",
    "tandoor": "57",
    "gas light": "57",

    # 58: Carpet / Dining carpet
    "carpet": "58",
    "dining carpet": "58",

    # 59: Coir mat
    "coir mat": "59",
    "coconut fibre mat": "59",

    # 61: Synthetic mat
    "synthetic mat": "61",
    "plastic mat": "61",
})

# ---------------------------------------------------------
# Catalogue batch 5: Codes 62–79
# ---------------------------------------------------------

ITEM_CODE_ALIASES.update({
    # 62: Side wall (tent)
    "side wall": "62",
    "tent side wall": "62",
    "tent wall": "62",

    # 63: Shamiana 10x10
    "shamiana": "63",
    "shamiyana": "63",
    "shamiana ten by ten": "63",
    "10x10 shamiana": "63",

    # 64: Special grand chair / Glass sofa
    "special grand chair": "64",
    "glass sofa": "64",
    "special chair": "64",

    # 65: Grand chair / Gas cylinder
    "grand chair": "65",
    "gas cylinder": "65",
    "nineteen kg gas cylinder": "65",
    "19 kg gas cylinder": "65",

    # 66: Stool / VIP chair
    "vip chair": "66",
    "vip stool": "66",
    "stool": "66",

    # 67: Table (steel/wood)
    "steel table": "67",
    "wooden table": "67",
    "wood table": "67",

    # 68: Plastic chair
    "plastic chair": "68",
    "plastic chairs": "68",
    "cheeru": "68",

    # 69: Stage table
    "stage table": "69",
    "stage table two point five feet": "69",
    "stage table 2.5 feet": "69",

    # 70: Platform
    "platform": "70",
    "platform one point five feet": "70",
    "platform 1.5 feet": "70",

    # 71: Red carpet / Bedding set
    "red carpet": "71",
    "bedding set": "71",
    "bed set": "71",

    # 72: Homa kunda
    "homa kunda": "72",
    "homa kund": "72",
    "fire pit": "72",

    # 73a: Hase mane
    "hase mane": "73a",

    # 73b: Three-legged stool
    "three legged stool": "73b",
    "three leg stool": "73b",
    "three legged chair": "73b",

    # 74: Measuring seru / Screen
    "measuring seru": "74",
    "seru": "74",
    "screen": "74",

    # 75: Fibre buffet plate / cup / spoon
    "fibre buffet plate": "75",
    "fiber buffet plate": "75",
    "fibre buffet cup": "75",
    "fibre buffet spoon": "75",
    "buffet set": "75",

    # 76a: Brass Ganesha
    "brass ganesha": "76a",
    "brass ganesh": "76a",

    # 76b: Brass elephant / pot
    "brass elephant": "76b",
    "brass pot": "76b",

    # 77a: Cooler
    "cooler": "77a",
    "air cooler": "77a",

    # 77b: Fan
    "fan": "77b",
    "electric fan": "77b",

    # 78: Canopy / Persian mat
    "canopy": "78",
    "tent canopy": "78",
    "persian mat": "78",

    # 79: Vehicle rent (service)
    "vehicle rent": "79",
    "vehicle rental": "79",
    "vehicle hire": "79",
    "car rent": "79",
})

# ---------------------------------------------------------
# Catalogue batch 6: Remaining catalogue entries
# ---------------------------------------------------------

ITEM_CODE_ALIASES.update({
    # Code 8: Ottale parata (wide tray)
    "ottale parata": "8",
    "ottale paratha": "8",
    "wide parata": "8",

    # Code 81: Mudde stick
    "mudde stick": "81",
    "mudde stirring stick": "81",

    # Code 82: Podium
    "podium": "82",

    # Code 83: Stone stove
    "stone stove": "83",
    "stone cooking stove": "83",

    # Code 84: Hot box
    "hot box": "84",
    "food hot box": "84",

    # Code 85: T-trolley
    "t trolley": "85",
    "t trolley cart": "85",
    "t shaped trolley": "85",

    # Code 86: Milk tub
    "milk tub": "86",
    "milk container": "86",

    # Code 9a: Coffee filter
    "coffee filter": "9a",

    # Code 9b: Coffee flask
    "coffee flask": "9b",
    "coffee thermos": "9b",
})
