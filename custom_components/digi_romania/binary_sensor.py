"""Binary sensors for Digi România."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DigiConfigEntry
from .entity import DigiEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: DigiConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([DigiUnpaidBinarySensor(coordinator), DigiOverdueBinarySensor(coordinator)])


class DigiUnpaidBinarySensor(DigiEntity, BinarySensorEntity):
    """On while there is at least one unpaid invoice."""

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "has_unpaid")

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data
        return data.unpaid_count > 0 if data else None


class DigiOverdueBinarySensor(DigiEntity, BinarySensorEntity):
    """On when an unpaid invoice is past its due date."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "overdue")

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data
        return data.overdue if data else None
