# Integration for AUX HVAC Devices
# Author: Jozef Moravcik
# email: jozef.moravcik@moravcik.eu

"""Reading and writing the registers of one AUX unit."""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, nullcontext
from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .connection import Connection, ModbusError
from .const import (
    CONF_INTERVAL,
    CONF_WRITE_ATTEMPTS,
    DOMAIN,
    PARAMETER_INTERVAL,
    PARAMETER_RETRY_INTERVAL,
    PING_INTERVAL,
    READ_ATTEMPTS,
    WRITE_REPLACE_DELAY,
    WRITE_VERIFY_DELAY,
    WRITE_VERIFY_INTERVAL,
    WRITE_VERIFY_TIMEOUT,
)
from .profiles import DeviceProfile, RegisterBlock
from .setpoints import SetpointMemory

_LOGGER = logging.getLogger(__name__)

type AuxConfigEntry = ConfigEntry[AuxCoordinator]


class AuxCoordinator(DataUpdateCoordinator[dict[int, int]]):
    """Holds the registers of one unit as {address: unsigned value}.

    While the unit is offline, only a ping is sent and there are no registers.
    """

    config_entry: AuxConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: AuxConfigEntry,
        config: Mapping[str, Any],
        profile: DeviceProfile,
        connection: Connection,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=timedelta(seconds=PING_INTERVAL),
        )
        self.online = False
        self._offline_logged = False
        self._online_interval = timedelta(seconds=int(config[CONF_INTERVAL]))
        self.profile = profile
        self.connection = connection
        self.write_attempts = int(config[CONF_WRITE_ATTEMPTS])
        # Changed right after each response, so the latest response always wins
        # even if polling and writing overlap.
        self._registers: dict[int, int] = {}
        self._due: dict[int, float] = {}
        self._failing: set[int] = set()
        self._write_lock = asyncio.Lock()
        self._locks: Counter[int] = Counter()
        self._cancellable: dict[int, object] = {}
        self._latest_write: dict[int, object] = {}
        self._active_writes: Counter[int] = Counter()
        self._closed = False
        self.setpoints = self._create_setpoint_memory()

    def _create_setpoint_memory(self) -> SetpointMemory | None:
        if self.profile.setpoint_memory is None:
            return None
        return SetpointMemory(self, self.profile.setpoint_memory)

    async def async_close(self) -> None:
        """Stop pending writes and close the connection."""
        self._closed = True
        await self.connection.close()

    async def _read(self, address: int, count: int) -> list[int]:
        """Read registers, repeating the request when it fails."""
        for attempt in range(1, READ_ATTEMPTS + 1):
            try:
                values = await self.connection.read(address, count)
            except ModbusError as err:
                _LOGGER.debug(
                    "%s: reading %s registers from %s failed (%s/%s): %s",
                    self.name, count, address, attempt, READ_ATTEMPTS, err,
                )
                if attempt == READ_ATTEMPTS or self._closed:
                    raise
            else:
                self._registers.update(enumerate(values, address))
                return values
        raise ModbusError("Not read")  # unreachable, the last attempt raises

    def _check_alive(self, address: int, values: list[int]) -> None:
        """Raise when a register that is never 0 on a running unit is 0."""
        for register in self.profile.alive_registers:
            index = register - address
            if 0 <= index < len(values) and values[index] == 0:
                raise ModbusError(f"No data from the unit (register {register} is 0)")

    async def _ping(self) -> None:
        """Send one small request; raise when the unit does not run."""
        ping = self.profile.ping
        values = await self.connection.read(ping.address, ping.count)
        self._check_alive(ping.address, values)

    def _set_online(self) -> None:
        if not self.online:
            _LOGGER.info("%s: communication established", self.name)
        self.online = True
        self._offline_logged = False
        self.update_interval = self._online_interval

    def _set_offline(self, reason: ModbusError) -> None:
        if self.online:
            _LOGGER.warning("%s: communication lost: %s", self.name, reason)
        elif not self._offline_logged:
            _LOGGER.warning("%s: no communication: %s", self.name, reason)
        self._offline_logged = True
        self.online = False
        self.update_interval = timedelta(seconds=PING_INTERVAL)
        self._registers.clear()
        self._due.clear()  # everything is read as soon as the unit is back
        self._failing.clear()

    async def _async_update_data(self) -> dict[int, int]:
        """Ping an offline unit; read all due blocks of an online one."""
        try:
            if not self.online:
                await self._ping()
            await self._read_blocks()
        except ModbusError as err:
            _LOGGER.debug("%s: offline: %s", self.name, err)
            if not self._closed:
                self._set_offline(err)
        return dict(self._registers)

    async def _read_blocks(self) -> None:
        """Read all blocks that are due; raise when the unit is offline."""
        now = self.hass.loop.time()
        for index, block in enumerate(self.profile.blocks):
            if block.parameters and now < self._due.get(block.address, 0):
                continue
            try:
                values = await self._read(block.address, block.count)
            except ModbusError as err:
                if index == 0 or self._closed:
                    # The unit does not respond, do not wait for the other blocks
                    raise
                self._block_failed(block, err)
                self._due[block.address] = now + PARAMETER_RETRY_INTERVAL
                continue
            if index == 0:
                self._check_alive(block.address, values)
                self._set_online()
            elif block.parameters and not any(values):
                # Not loaded by the unit yet, try again in the next cycle
                self._drop(block)
                continue
            self._failing.discard(block.address)
            self._due[block.address] = now + PARAMETER_INTERVAL

    def _drop(self, block: RegisterBlock) -> None:
        for address in range(block.address, block.address + block.count):
            self._registers.pop(address, None)

    def _block_failed(self, block: RegisterBlock, err: ModbusError) -> None:
        if not block.parameters:
            self._drop(block)
        if block.address not in self._failing:
            self._failing.add(block.address)
            _LOGGER.warning(
                "%s: cannot read registers %s-%s: %s",
                self.name, block.address, block.address + block.count - 1, err,
            )

    @callback
    def _publish(self) -> None:
        """Show a register that was read outside of the regular reading.

        Unlike async_set_updated_data, it does not postpone the regular reading,
        which would otherwise not run at all while a write is being repeated.
        """
        self.data = dict(self._registers)
        self.async_update_listeners()

    async def async_read_register(self, address: int) -> int | None:
        """Return the current value of a register, the last known one on error.

        Parameters are read rarely and can be changed on the wired controller.
        """
        try:
            self._registers[address] = (await self.connection.read(address, 1))[0]
        except ModbusError as err:
            _LOGGER.debug("%s: reading register %s failed: %s", self.name, address, err)
        else:
            self._publish()
        return self._registers.get(address)

    def is_locked(self, address: int) -> bool:
        """Return whether the register cannot be changed because of a write."""
        return self._locks[address] > 0

    def is_cancellable(self, address: int) -> bool:
        """Return whether a write that can be cancelled is in progress."""
        return address in self._cancellable

    @contextmanager
    def write_lock(
        self, address: int, *, cancellable: bool = False, cancel: bool = False
    ) -> Iterator[None]:
        """Lock a register and those depending on it until the write is done.

        Another change in the meantime is refused, not queued. The exception is
        cancel: it replaces a write that was started as cancellable.
        """
        if self._locks[address] and not (cancel and address in self._cancellable):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="write_in_progress"
            )
        registers = {address}.union(
            *(group for group in self.profile.write_groups if address in group)
        )
        self._cancellable.pop(address, None)
        token = object()
        if cancellable:
            self._cancellable[address] = token
        self._locks.update(registers)
        self.async_update_listeners()
        try:
            yield
        finally:
            self._locks.subtract(registers)
            if self._cancellable.get(address) is token:
                del self._cancellable[address]
            self.async_update_listeners()

    async def async_write(
        self,
        address: int,
        value: int,
        *,
        urgent: bool = False,
        attempts: int | None = None,
    ) -> None:
        """Write a register and repeat it until the unit confirms the value.

        The unit often ignores a write, so only the value read back counts.
        Call it inside write_lock. A newer write to the same register cancels this
        one. An urgent write does not wait for writes to other registers.
        """
        if not self.online:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_offline",
                translation_placeholders={"name": self.name},
            )
        value &= 0xFFFF
        attempts = attempts or self.write_attempts
        token = self._latest_write[address] = object()
        delay = (
            WRITE_REPLACE_DELAY if self._active_writes[address] else WRITE_VERIFY_DELAY
        )
        self._active_writes[address] += 1
        try:
            async with nullcontext() if urgent else self._write_lock:
                for attempt in range(1, attempts + 1):
                    self._check_not_cancelled(address, token)
                    if self._closed or not self.online:
                        break
                    if await self._write_once(
                        address, value, token, delay, f"{attempt}/{attempts}"
                    ):
                        return
        finally:
            self._active_writes[address] -= 1
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="write_failed",
            translation_placeholders={
                "name": self.name,
                "address": str(address),
                "value": str(value),
                "attempts": str(attempts),
            },
        )

    def cancel_write(self, address: int) -> None:
        """Stop repeating a write to the register."""
        self._latest_write[address] = object()

    def _check_not_cancelled(self, address: int, token: object) -> None:
        """Raise when a newer write to the register has replaced this one."""
        if self._latest_write[address] is not token:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="write_cancelled"
            )

    async def _write_once(
        self, address: int, value: int, token: object, delay: float, attempt: str
    ) -> bool:
        """Write once and return whether the unit shows the value in time."""
        error: ModbusError | None = None
        actual: int | None = None
        try:
            await self.connection.write(address, value)
        except ModbusError as err:
            error = err  # the unit may have taken the value anyway
        deadline = self.hass.loop.time() + WRITE_VERIFY_TIMEOUT
        await asyncio.sleep(delay)
        while True:
            self._check_not_cancelled(address, token)
            try:
                actual = (await self.connection.read(address, 1))[0]
            except ModbusError as err:
                error = err
            else:
                # The reading may have started before a newer write
                self._check_not_cancelled(address, token)
                changed = self._registers.get(address) != actual
                self._registers[address] = actual
                if changed or actual == value:
                    self._publish()
                if actual == value:
                    return True
            if self._closed or not self.online or self.hass.loop.time() >= deadline:
                break
            await asyncio.sleep(WRITE_VERIFY_INTERVAL)
        _LOGGER.debug(
            "%s: writing %s to register %s not confirmed (%s), read back %s: %s",
            self.name, value, address, attempt, actual, error,
        )
        return False
