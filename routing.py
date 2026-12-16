# Демонстрационные расстояния задаются сервером, а не клиентом.
# Для реального сервиса этот справочник заменяется маршрутизатором.
ROUTES = {
    ("томск, проспект ленина, 40", "томск, улица вершинина, 74"): 8,
    ("томск, улица вершинина, 74", "томск, проспект ленина, 40"): 8,
}


def route_distance(pickup_address: str, destination_address: str) -> int:
    key = (pickup_address.strip().casefold(), destination_address.strip().casefold())
    if key not in ROUTES:
        raise ValueError("Маршрут отсутствует в справочнике")
    return ROUTES[key]
