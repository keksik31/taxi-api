from models import RideStatus

PREVIOUS_STATUSES = {
    RideStatus.ACCEPTED: (RideStatus.PENDING,),
    RideStatus.IN_PROGRESS: (RideStatus.ACCEPTED,),
    RideStatus.COMPLETED: (RideStatus.IN_PROGRESS,),
    RideStatus.CANCELLED: (RideStatus.PENDING, RideStatus.ACCEPTED),
}


def calculate_price(base_price: int, price_per_km: int, distance_km: int) -> int:
    return base_price + price_per_km * distance_km
