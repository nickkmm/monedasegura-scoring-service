"""Colombian cities and spherical-earth helpers (R = 6371 km) used to relocate Sparkov rows."""

import numpy as np

EARTH_RADIUS_KM = 6371.0

# (name, population, lat, lon)
COLOMBIAN_CITIES = (
    ("Bogotá", 7900000, 4.7110, -74.0721),
    ("Medellín", 2600000, 6.2442, -75.5812),
    ("Cali", 2300000, 3.4516, -76.5320),
    ("Barranquilla", 1300000, 10.9685, -74.7813),
    ("Cartagena", 1000000, 10.3910, -75.4794),
    ("Cúcuta", 780000, 7.8939, -72.5078),
    ("Bucaramanga", 610000, 7.1193, -73.1227),
    ("Santa Marta", 540000, 11.2408, -74.1990),
    ("Ibagué", 540000, 4.4389, -75.2322),
    ("Villavicencio", 530000, 4.1420, -73.6266),
    ("Montería", 490000, 8.7479, -75.8814),
    ("Pereira", 480000, 4.8133, -75.6961),
    ("Manizales", 450000, 5.0703, -75.5138),
    ("Pasto", 390000, 1.2136, -77.2811),
    ("Neiva", 360000, 2.9273, -75.2819),
    ("Armenia", 300000, 4.5339, -75.6811),
)


def haversine_km(lat1, lon1, lat2, lon2):
    """Great-circle distance in km between two points given in degrees."""
    phi1, lam1, phi2, lam2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = (
        np.sin((phi2 - phi1) / 2) ** 2
        + np.cos(phi1) * np.cos(phi2) * np.sin((lam2 - lam1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def initial_bearing_deg(lat1, lon1, lat2, lon2):
    """Initial bearing in degrees, in [0, 360), from point 1 towards point 2."""
    phi1, lam1, phi2, lam2 = map(np.radians, (lat1, lon1, lat2, lon2))
    dlam = lam2 - lam1
    y = np.sin(dlam) * np.cos(phi2)
    x = np.cos(phi1) * np.sin(phi2) - np.sin(phi1) * np.cos(phi2) * np.cos(dlam)
    return np.mod(np.degrees(np.arctan2(y, x)), 360.0)


def destination_point(lat, lon, distance_km, bearing_deg):
    """The point reached from (lat, lon) after distance_km along bearing_deg; lon in [-180, 180)."""
    phi1, lam1, theta = map(np.radians, (lat, lon, bearing_deg))
    delta = np.asarray(distance_km) / EARTH_RADIUS_KM
    phi2 = np.arcsin(np.sin(phi1) * np.cos(delta) + np.cos(phi1) * np.sin(delta) * np.cos(theta))
    lam2 = lam1 + np.arctan2(
        np.sin(theta) * np.sin(delta) * np.cos(phi1),
        np.cos(delta) - np.sin(phi1) * np.sin(phi2),
    )
    lon2 = np.mod(np.degrees(lam2) + 180.0, 360.0) - 180.0
    return np.degrees(phi2), lon2
