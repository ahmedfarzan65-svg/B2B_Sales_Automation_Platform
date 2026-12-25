from django.conf import settings

from config.settings import _database, _pooled


def test_app_connections_are_pooled_and_bounded():
    """Persistent per-thread connections once exhausted PostgreSQL under a burst of requests."""
    database = _pooled(_database(f"postgresql://u:p@127.0.0.1:{settings.DATABASES['default']['PORT']}/x"))
    assert database["OPTIONS"]["pool"]["max_size"] <= 20
    assert not database.get("CONN_MAX_AGE")
