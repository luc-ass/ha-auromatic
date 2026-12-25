"""Warmwasserspeicher als eigene Entität statt als lose Sensoren."""

from __future__ import annotations

from typing import Any

from homeassistant.components.water_heater import (
    WaterHeaterEntity,
    WaterHeaterEntityFeature,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import HWC_MODE_OPTIONS
from .coordinator import AuromaticConfigEntry
from .ebusd import EbusdError
from .entity import AuromaticEntity, CircuitDescription, async_add_available

# Schreibend: der eBUS ist langsam, Befehle laufen nacheinander.
PARALLEL_UPDATES = 1

DESCRIPTION = CircuitDescription(
    key="hot_water", circuit="hwc", message="Status", field=2,
    status_message="Storage1Sensor2", status_field=1, name=None,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AuromaticConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_available(
        entry, async_add_entities, (DESCRIPTION,),
        lambda description: AuromaticWaterHeater(coordinator, description, entry.entry_id),
    )


class AuromaticWaterHeater(AuromaticEntity, WaterHeaterEntity):
    """Speichertemperatur, Sollwert und Betriebsart in einer Karte."""

    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    # Nur Auto, Ein und Aus -- so führt es die Bedienungsanleitung
    # (0020094390, Tab. 3.3) für Warmwasser- und Zirkulationskreis gemeinsam.
    # Das Register nähme "eco" und "low" an, weil die ebusd-Definition es als
    # "mcmode" führt; am Bedienteil stünde dann eine Betriebsart, die sein
    # Menü nicht kennt.
    _attr_operation_list = HWC_MODE_OPTIONS
    _attr_min_temp = 35.0
    _attr_max_temp = 70.0
    # Das Register TempDesired2 ist vom Typ "temp1" und löst 0,5 K auf.
    _attr_target_temperature_step = 0.5
    _attr_supported_features = (
        WaterHeaterEntityFeature.TARGET_TEMPERATURE
        | WaterHeaterEntityFeature.OPERATION_MODE
    )

    @property
    def native_current_temperature(self) -> float | None:
        raw = self.raw_value
        return float(raw) if raw is not None else None

    @property
    def native_target_temperature(self) -> float | None:
        raw = self.coordinator.value("hwc", "TempDesired2")
        return float(raw) if raw is not None else None

    @property
    def current_operation(self) -> str | None:
        raw = self.coordinator.value("hwc", "Mode", 1)
        return raw if raw in HWC_MODE_OPTIONS else None

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        await self._write("TempDesired2", f"{temperature:.1f}", "TempDesired2")

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        await self._write("OperatingMode2", operation_mode, "Mode")

    async def _write(self, message: str, value: str, read_message: str) -> None:
        """Schreiben geht auf das r;w-Register selbst, nicht auf die
        Sammelnachricht 'Mode' -- die trägt beim Warmwasser die
        Teleswitch-Betriebsart und den Tag-/Nachtzustand im selben Telegramm."""
        try:
            await self.coordinator.async_write("hwc", message, value, read_message)
        except EbusdError as err:
            raise HomeAssistantError(f"Warmwasser konnte nicht gesetzt werden: {err}") from err
