def get_dsn(settings) -> str:
    return f"{settings.database_host}/{settings.database_port}:{settings.database_name}"
