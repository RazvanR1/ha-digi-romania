"""Base entity for Digi România."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import BASE_URL, DOMAIN
from .coordinator import DigiDataUpdateCoordinator


class DigiEntity(CoordinatorEntity[DigiDataUpdateCoordinator]):
    """Common device info and naming."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DigiDataUpdateCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id or entry.entry_id)},
            name="Digi România",
            manufacturer="DIGI Romania S.A.",
            model="Cont client",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=f"{BASE_URL}/my-account",
        )
