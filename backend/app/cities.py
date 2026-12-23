"""Built-in city coordinates, so locations never need an outside lookup."""

from math import asin, cos, radians, sin, sqrt

CITIES: dict[str, tuple[float, float]] = {
    "Mumbai": (19.076, 72.877),
    "Delhi": (28.614, 77.209),
    "Bengaluru": (12.972, 77.594),
    "Hyderabad": (17.385, 78.487),
    "Pune": (18.520, 73.857),
    "Chennai": (13.083, 80.270),
    "Kolkata": (22.573, 88.364),
    "Ahmedabad": (23.023, 72.571),
    "London": (51.507, -0.128),
    "Frankfurt": (50.110, 8.682),
    "Amsterdam": (52.368, 4.904),
    "Paris": (48.857, 2.352),
    "New York": (40.713, -74.006),
    "San Francisco": (37.775, -122.419),
    "Toronto": (43.653, -79.383),
    "Sao Paulo": (-23.551, -46.633),
    "Dubai": (25.205, 55.271),
    "Singapore": (1.352, 103.820),
    "Hong Kong": (22.319, 114.169),
    "Tokyo": (35.676, 139.650),
    "Sydney": (-33.869, 151.209),
    "Moscow": (55.756, 37.617),
    "Lagos": (6.524, 3.379),
    "Johannesburg": (-26.204, 28.047),
}


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two points."""
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * 6371 * asin(sqrt(a))
