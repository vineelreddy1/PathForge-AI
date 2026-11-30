import os
import certifi
import mysql.connector
from dotenv import load_dotenv

load_dotenv()


def get_db_name():
    """Return configured database name with safe local fallback."""
    return (os.getenv("DB_NAME") or "learning_path_generator").strip()


def get_db_config(include_database=True):
    """
    Build MySQL/TiDB connection config from environment variables.
    Automatically enables SSL/TLS when DB_HOST != 'localhost'.
    """
    db_host = (os.getenv("DB_HOST") or "localhost").strip()
    db_port_raw = (os.getenv("DB_PORT") or "3306").strip()
    db_port = int(db_port_raw) if db_port_raw else 3306
    db_user = (os.getenv("DB_USER") or "root").strip()
    db_password = os.getenv("DB_PASSWORD") or ""
    db_ssl_ca = (os.getenv("DB_SSL_CA") or "").strip()

    config = {
        "host": db_host,
        "port": db_port,
        "user": db_user,
        "password": db_password,
        "charset": "utf8mb4",
    }

    if include_database:
        config["database"] = get_db_name()

    if db_host != "localhost" or db_ssl_ca:
        config["ssl_ca"] = db_ssl_ca or certifi.where()
        config["ssl_verify_cert"] = True

    return config


def get_db_connection(include_database=True):
    """Open and return a MySQL/TiDB connection."""
    return mysql.connector.connect(**get_db_config(include_database=include_database))
