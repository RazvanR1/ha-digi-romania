"""Sensors for Digi România."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DigiConfigEntry
from .api import DigiAccountData
from .entity import DigiEntity

CURRENCY = "RON"


def _days_until_due(data: DigiAccountData) -> int | None:
    due = data.next_due_date
    return (due - date.today()).days if due else None


def _latest_attrs(data: DigiAccountData) -> dict[str, Any]:
    inv = data.latest_invoice
    return inv.as_dict() if inv else {}


def _unpaid_attrs(data: DigiAccountData) -> dict[str, Any]:
    return {"facturi": [inv.as_dict() for inv in data.unpaid_invoices]}


def _history_attrs(data: DigiAccountData) -> dict[str, Any]:
    return {"facturi": [inv.as_dict() for inv in data.invoices[:12]]}


def _services_attrs(data: DigiAccountData) -> dict[str, Any]:
    return {
        "servicii": [
            {"tip": s.kind, "nume": s.name, "activ": s.active, "stare": s.status}
            for s in data.services
        ]
    }


def _internet_attrs(data: DigiAccountData) -> dict[str, Any]:
    net = data.internet
    if net is None:
        return {}
    return {"abonament": net.plan, "cont": net.account, "ipv6": net.ipv6}


@dataclass(frozen=True, kw_only=True)
class DigiSensorDescription(SensorEntityDescription):
    value_fn: Callable[[DigiAccountData], Any]
    attrs_fn: Callable[[DigiAccountData], dict[str, Any]] | None = None
    available_fn: Callable[[DigiAccountData], bool] = lambda _: True


SENSORS: tuple[DigiSensorDescription, ...] = (
    DigiSensorDescription(
        key="amount_due",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CURRENCY,
        suggested_display_precision=2,
        value_fn=lambda d: d.unpaid_total,
        attrs_fn=_unpaid_attrs,
    ),
    DigiSensorDescription(
        key="unpaid_invoices",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.unpaid_count,
    ),
    DigiSensorDescription(
        key="next_due_date",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda d: d.next_due_date,
    ),
    DigiSensorDescription(
        key="days_until_due",
        native_unit_of_measurement=UnitOfTime.DAYS,
        value_fn=_days_until_due,
    ),
    DigiSensorDescription(
        key="last_invoice_amount",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CURRENCY,
        suggested_display_precision=2,
        value_fn=lambda d: d.latest_invoice.amount if d.latest_invoice else None,
        attrs_fn=_latest_attrs,
    ),
    DigiSensorDescription(
        key="last_invoice_date",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda d: d.latest_invoice.issue_date if d.latest_invoice else None,
        attrs_fn=_history_attrs,
    ),
    DigiSensorDescription(
        key="active_services",
        value_fn=lambda d: sum(1 for s in d.services if s.active),
        attrs_fn=_services_attrs,
    ),
    DigiSensorDescription(
        key="public_ipv4",
        value_fn=lambda d: d.internet.ipv4 if d.internet else None,
        attrs_fn=_internet_attrs,
        available_fn=lambda d: d.internet is not None,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    DigiSensorDescription(
        key="client_code",
        value_fn=lambda d: d.client_code,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    DigiSensorDescription(
        key="last_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda d: d.fetched_at,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: DigiConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(DigiSensor(coordinator, desc) for desc in SENSORS)


class DigiSensor(DigiEntity, SensorEntity):
    entity_description: DigiSensorDescription

    def __init__(self, coordinator, description: DigiSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.coordinator.data is not None
            and self.entity_description.available_fn(self.coordinator.data)
        )

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs_fn
        return fn(self.coordinator.data) if fn else None
