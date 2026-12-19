"""Prefer native mysqlclient; fall back to PyMySQL only when it is unavailable."""

try:
    import MySQLdb  # noqa: F401
except ImportError:
    try:
        import pymysql

        pymysql.install_as_MySQLdb()
    except ImportError:
        # Django will report the missing MySQL driver when the database is used.
        pass
