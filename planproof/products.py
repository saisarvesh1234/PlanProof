"""Map product phrases into the trained vocabulary without relabelling training posts."""

import re

from .data import TOPICS
from .discovery import tags

# Product descriptions only. Changing the historical title matcher would
# invalidate the existing forecasts, eligibility tests and replay.
PRODUCTS = {
    "gadgets": "smartwatch|smartwatches|smart watch|smart watches|wearable|wearables|fitness tracker|fitness trackers|smart ring|smart rings|tablet|tablets|power bank|power banks|charger|chargers|smartphone|smartphones|robot vacuum|electronics|tech|technology|smart home|smart glasses|smart tv|smart tvs|electric scooter|electric bike|ev|electric vehicle",
    "laptops": "notebook computer|laptop|macbook|chromebook",
    "audio": "wireless speaker|earbuds|earphones|headphones|earbuds|speaker|earbud",
    "gaming": "game|video game|mobile game|gaming chair|e sports|esport|gaming mouse",
    "fitness": "sportswear|athleisure|activewear|workout app|resistance band|gym membership|gym equipment|sports drink|sports|cricket|football|basketball",
    "shoes": "shoes|shoe|trainer|trainers|sneaker|sneakers|running shoes|footwear",
    "nutrition": "supplement|supplements|meal replacement|energy drink|energy drinks|health drink|vitamins|electrolytes|oat milk|plant based milk",
    "snacks": "chocolate|cookies|cookie|chips|biscuits|energy bar|energy bars|granola bar|snack bar",
    "cooking": "air fryer|air fryers|cookware|cookbook|meal kit|blender|mixer grinder|kitchenware|rice cooker|food delivery|spices",
    "dining": "restaurant|restaurant chain|cafe|bakery|pizzeria",
    "travel": "holiday|holiday package|trip planner|luggage|suitcase|backpack|airline|flight booking|resort|tour package|car rental|road trip",
    "photography": "mirrorless|tripod|action cam|photo editor|camera lens",
    "fashion": "t shirt|t shirts|tshirt|tshirts|hoodie|hoodies|apparel|streetwear|handbags|handbag|sunglasses|denim|clothing brand|saree|kurta|watches|watch brand",
    "beauty": "perfume|perfumes|deodorant|fragrance|grooming|nail polish|lip balm|personal care",
    "skincare": "face wash|facewash|cleanser|skin care|moisturiser|moisturisers|face cream|acne cream",
    "finance": "credit card|debit card|bank account|banking app|payment app|wallet app|upi|fintech|mutual fund|insurance|budgeting app|savings app|investment app",
    "education": "edtech|ed tech|online course|course|tutoring|tuition|study app|learning app|language app|exam prep|scholarship|tutorials|certification",
    "coding": "bootcamp|developer tool|programming course|web development|ai assistant|software|productivity app|saas|coding app",
    "careers": "internship|job search|job portal|resume builder|recruitment",
    "cleaning": "detergent|vacuum cleaner|dishwasher|laundry",
    "decor": "home decor|home furnishings|interior design|homeware|lighting",
    "wellness": "mental health|meditation app|sleep tracker|self care|spa|sleep app",
    "music": "concert|album|song release|new single|music festival|guitar|piano|musical instrument|music app",
    "movies": "film|film release|web series|ott|streaming service|movie trailer",
    "shopping": "marketplace|ecommerce|e commerce|online store|retail|sale event",
    "books": "novel|book|audiobook|audiobooks|ebook|ebooks|book launch",
}
PHRASES = {
    phrase: topic for topic, terms in PRODUCTS.items() for phrase in terms.split("|")
}
PATTERN = re.compile(
    r"\b(?:" + "|".join(map(re.escape, sorted(PHRASES, key=len, reverse=True))) + r")\b"
)


def product_topics(text):
    normalized = re.sub(r"[\s-]+", " ", text.casefold())
    mapped = [PHRASES[m[0]] for m in PATTERN.finditer(normalized)]
    direct = tags(normalized)
    return list(dict.fromkeys(t for t in direct + mapped if t in TOPICS))
