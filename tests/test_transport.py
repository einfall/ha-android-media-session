"""Offline tests for ADB authentication, command lifecycle and Wake-on-LAN."""

import asyncio
from datetime import timezone
import importlib.util
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch


_PATH = Path(__file__).resolve().parents[1] / "custom_components/wohnzimmer_adb/transport.py"
_SPEC = importlib.util.spec_from_file_location("tv_transport", _PATH)
transport = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(transport)


class TransportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.hass = SimpleNamespace(
            config=SimpleNamespace(path=lambda name: str(self.root / name)),
            async_add_executor_job=asyncio.to_thread,
        )
        self.devices = []

        def factory(host, port, default_transport_timeout_s):
            device = SimpleNamespace(
                available=False, shell=AsyncMock(return_value=b"result"), close=AsyncMock()
            )

            async def connect(**kwargs):
                device.available = True
                return True

            device.connect = AsyncMock(side_effect=connect)
            self.devices.append(device)
            return device

        def generate(path):
            Path(path).write_bytes(b"test key")
            Path(path + ".pub").write_bytes(b"test public")

        def signer(path):
            return Path(path).read_bytes(), Path(path + ".pub").read_bytes()

        self.factory = Mock(side_effect=factory)
        self.keygen = Mock(side_effect=generate)
        modules = patch.dict(sys.modules, {
            "adb_shell.adb_device_async": SimpleNamespace(AdbDeviceTcpAsync=self.factory),
            "adb_shell.auth.keygen": SimpleNamespace(keygen=self.keygen),
            "adb_shell.auth.sign_cryptography": SimpleNamespace(CryptographySigner=signer),
        })
        modules.start()
        self.addCleanup(modules.stop)
        self.client = transport.DirectADB(self.hass, "tv.local", 5555)

    async def test_parallel_devices_share_identity_but_not_sockets(self):
        other = transport.DirectADB(self.hass, "second.local", 5556)
        await asyncio.gather(self.client.connect(), other.connect(), self.client.connect())
        self.keygen.assert_called_once()
        self.assertEqual(len(self.devices), 2)
        self.assertEqual({call.args for call in self.factory.call_args_list},
                         {("tv.local", 5555), ("second.local", 5556)})
        self.assertIs(self.client.last_connected.tzinfo, timezone.utc)
        for device in self.devices:
            self.assertEqual(device.connect.await_args.kwargs["rsa_keys"],
                             [(b"test key", b"test public")])
        await self.client.close()
        await self.client.close()
        self.assertFalse(self.client.connected)
        self.assertTrue(other.connected)
        await self.client.connect()
        self.assertTrue(self.client.connected)
        self.assertEqual(len(self.devices), 3)
        self.keygen.assert_called_once()

    async def test_missing_ha_key_never_created_or_overwritten(self):
        client = transport.DirectADB(self.hass, "tv.local", 5555, use_ha_key=True)
        path = self.root / ".storage/androidtv_adbkey"
        path.parent.mkdir()
        path.write_bytes(b"existing")
        with self.assertRaises(transport.ADBError) as err:
            await client.connect()
        self.assertEqual(err.exception.reason, "key_error")
        self.assertNotIn(str(path), str(err.exception))
        self.assertFalse(client.connected)
        self.factory.assert_not_called()
        path.with_suffix(".pub").write_bytes(b"existing pub")
        await client.connect()
        self.assertEqual(self.devices[0].connect.await_args.kwargs["rsa_keys"],
                         [(b"existing", b"existing pub")])
        self.keygen.assert_not_called()
        self.assertEqual(path.read_bytes(), b"existing")

    async def test_broken_keypair_is_not_replaced(self):
        await self.client.connect()
        key = self.root / ".storage/wohnzimmer_adb_key/adbkey"
        key.with_suffix(".pub").unlink()
        new_client = transport.DirectADB(self.hass, "tv.local", 5555)
        with self.assertRaisesRegex(transport.ADBError, "^key_error$"):
            await new_client.connect()
        self.keygen.assert_called_once()
        self.assertEqual(key.read_bytes(), b"test key")

    async def test_authorization_failure_and_network_failure_differ(self):
        for prompt, reason in [(True, "not_authorized"), (False, "cannot_connect")]:
            async def fail(**kwargs):
                if prompt:
                    kwargs["auth_callback"](None)
                raise TimeoutError("private details")

            device = SimpleNamespace(available=False, connect=fail, close=AsyncMock())
            self.factory.side_effect = [device]
            with self.assertRaises(transport.ADBError) as err:
                await self.client.connect()
            self.assertEqual(str(err.exception), reason)
            self.assertIsNone(self.client.last_connected)
            self.assertFalse(self.client.connected)
            device.close.assert_awaited_once()

    async def test_serialized_and_decoded(self):
        await self.client.connect()
        device = self.devices[0]
        running = []

        async def shell(command, decode):
            self.assertFalse(decode)
            self.assertFalse(running)
            running.append(command)
            await asyncio.sleep(0)
            return running.pop().encode() + b"\xff"

        device.shell.side_effect = shell
        results = await asyncio.gather(*(self.client.adb_shell(cmd) for cmd in ["a", "b"]))
        self.assertEqual(results, ["a\ufffd", "b\ufffd"])
        self.assertEqual(len(self.devices), 1)

    async def test_timeout_does_not_repeat_key(self):
        await self.client.connect()
        first = self.devices[0]
        first.shell.side_effect = TimeoutError("private command")
        with self.assertRaisesRegex(transport.ADBError, "^cannot_connect$"):
            await self.client.adb_shell("input keyevent 23")
        self.assertFalse(self.client.connected)
        first.shell.assert_awaited_once_with("input keyevent 23", decode=False)
        first.close.assert_awaited_once()
        self.assertEqual(await self.client.adb_shell("echo result"), "result")
        self.devices[1].shell.assert_awaited_once_with("echo result", decode=False)

    async def test_cancellation_releases_socket_and_lock(self):
        await self.client.connect()
        first = self.devices[0]
        started = asyncio.Event()

        async def blocked(*args, **kwargs):
            started.set()
            await asyncio.Event().wait()

        first.shell.side_effect = blocked
        task = asyncio.create_task(self.client.adb_shell("dumpsys power"))
        await asyncio.wait_for(started.wait(), 1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        first.close.assert_awaited_once()
        self.assertFalse(self.client.connected)
        await asyncio.wait_for(self.client.connect(), 1)
        self.assertTrue(self.client.connected)

    async def test_wake_packet_and_validation(self):
        mac = "02:ab:cd:ef:12:34"
        for text in [mac, mac.replace(":", "-"), mac.replace(":", "")]:
            self.assertEqual(transport.normalize_mac(text), mac.upper())
        with patch.object(transport, "socket") as module:
            socket = module.socket
            for bad in ["00" * 6, "ff" * 6, "01" * 6, "bad", "ab:cd-ef:34:12:00", None]:
                with self.assertRaises(transport.ADBError):
                    await transport.async_wake(self.hass, bad)
            socket.assert_not_called()
            await transport.async_wake(self.hass, mac)
            sock = socket.return_value.__enter__.return_value
            sock.sendto.assert_called_once_with(
                b"\xff" * 6 + bytes.fromhex("02abcdef1234") * 16, ("255.255.255.255", 9)
            )


if __name__ == "__main__":
    unittest.main()
