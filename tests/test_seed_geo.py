import numpy as np
import pytest

from app.seed.geo import (
    COLOMBIAN_CITIES,
    destination_point,
    haversine_km,
    initial_bearing_deg,
)


def test_cities_are_the_sixteen_from_the_spec():
    assert len(COLOMBIAN_CITIES) == 16
    assert COLOMBIAN_CITIES[0] == ("Bogotá", 7900000, 4.7110, -74.0721)
    assert COLOMBIAN_CITIES[-1] == ("Armenia", 300000, 4.5339, -75.6811)


def test_bogota_medellin_distance():
    (_, _, lat1, lon1), (_, _, lat2, lon2) = COLOMBIAN_CITIES[:2]
    assert 230 < haversine_km(lat1, lon1, lat2, lon2) < 250


@pytest.mark.parametrize(
    ("lat", "lon", "distance", "bearing"),
    [(4.711, -74.0721, 2.5, 37.0), (6.2442, -75.5812, 100.0, 300.0), (-33.0, 179.9, 50.0, 90.0)],
)
def test_destination_point_round_trips(lat, lon, distance, bearing):
    lat2, lon2 = destination_point(lat, lon, distance, bearing)
    assert -180 <= lon2 < 180
    assert haversine_km(lat, lon, lat2, lon2) == pytest.approx(distance, abs=1e-6)
    assert initial_bearing_deg(lat, lon, lat2, lon2) == pytest.approx(bearing, abs=1e-6)


def test_helpers_are_vectorized():
    lat = np.array([4.711, 6.2442])
    lon = np.array([-74.0721, -75.5812])
    lat2, lon2 = destination_point(lat, lon, np.array([1.0, 2.0]), np.array([0.0, 180.0]))
    np.testing.assert_allclose(haversine_km(lat, lon, lat2, lon2), [1.0, 2.0])
    bearing = initial_bearing_deg(lat, lon, lat2, lon2)
    assert ((bearing >= 0) & (bearing < 360)).all()
