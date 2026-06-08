from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import socket
import sys
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("paho.mqtt.client")

from motor_studio.mqtt_client import MqttGatewayClient
from motor_studio.mqtt_loopback import LoopbackObserver, wait_until
from motor_studio.mqtt_simulator import MqttDeviceSimulator, SimulatorConfig


def encode_remaining_length(value: int) -> bytes:
    encoded = bytearray()
    while True:
        byte = value % 128
        value //= 128
        if value > 0:
            byte |= 0x80
        encoded.append(byte)
        if value == 0:
            return bytes(encoded)


def encode_string(value: str) -> bytes:
    payload = value.encode("utf-8")
    return len(payload).to_bytes(2, "big") + payload


def decode_remaining_length(sock: socket.socket) -> int | None:
    multiplier = 1
    value = 0
    while True:
        raw = sock.recv(1)
        if not raw:
            return None
        byte = raw[0]
        value += (byte & 127) * multiplier
        if (byte & 128) == 0:
            return value
        multiplier *= 128


def read_exact(sock: socket.socket, size: int) -> bytes | None:
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            return None
        data.extend(chunk)
    return bytes(data)


def read_string(payload: bytes, offset: int) -> tuple[str, int]:
    size = int.from_bytes(payload[offset : offset + 2], "big")
    offset += 2
    return payload[offset : offset + size].decode("utf-8"), offset + size


@dataclass
class MqttTestSession:
    sock: socket.socket
    lock: threading.Lock = field(default_factory=threading.Lock)
    subscriptions: dict[str, int] = field(default_factory=dict)
    next_packet_id: int = 1

    def send(self, packet: bytes) -> None:
        with self.lock:
            self.sock.sendall(packet)

    def alloc_packet_id(self) -> int:
        with self.lock:
            packet_id = self.next_packet_id
            self.next_packet_id += 1
            if self.next_packet_id > 0xFFFF:
                self.next_packet_id = 1
            return packet_id


class MqttTestBroker:
    def __init__(self) -> None:
        self.host = "127.0.0.1"
        self.port = 0
        self._server: socket.socket | None = None
        self._accept_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._sessions: list[MqttTestSession] = []
        self._retained: dict[str, tuple[bytes, int]] = {}

    def start(self) -> None:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((self.host, 0))
        server.listen(8)
        server.settimeout(0.2)
        self._server = server
        self.port = int(server.getsockname()[1])
        self._accept_thread = threading.Thread(target=self._accept_loop, name="test-mqtt-broker", daemon=True)
        self._accept_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._server is not None:
            try:
                self._server.close()
            except OSError:
                pass
        with self._lock:
            sessions = list(self._sessions)
        for session in sessions:
            try:
                session.sock.close()
            except OSError:
                pass
        if self._accept_thread is not None:
            self._accept_thread.join(timeout=1.0)

    def _accept_loop(self) -> None:
        assert self._server is not None
        while not self._stop_event.is_set():
            try:
                client, _ = self._server.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            client.settimeout(0.5)
            session = MqttTestSession(client)
            with self._lock:
                self._sessions.append(session)
            threading.Thread(target=self._client_loop, args=(session,), daemon=True).start()

    def _client_loop(self, session: MqttTestSession) -> None:
        try:
            while not self._stop_event.is_set():
                packet = self._read_packet(session.sock)
                if packet is None:
                    break
                packet_type, flags, payload = packet
                if packet_type == 1:
                    session.send(b"\x20\x02\x00\x00")
                elif packet_type == 3:
                    self._handle_publish(session, flags, payload)
                elif packet_type == 4:
                    continue
                elif packet_type == 8:
                    self._handle_subscribe(session, payload)
                elif packet_type == 12:
                    session.send(b"\xd0\x00")
                elif packet_type == 14:
                    break
        finally:
            with self._lock:
                if session in self._sessions:
                    self._sessions.remove(session)
            try:
                session.sock.close()
            except OSError:
                pass

    def _read_packet(self, sock: socket.socket) -> tuple[int, int, bytes] | None:
        try:
            first = sock.recv(1)
            if not first:
                return None
            remaining_length = decode_remaining_length(sock)
            if remaining_length is None:
                return None
            payload = read_exact(sock, remaining_length)
            if payload is None:
                return None
            return first[0] >> 4, first[0] & 0x0F, payload
        except OSError:
            return None

    def _handle_subscribe(self, session: MqttTestSession, payload: bytes) -> None:
        packet_id = payload[:2]
        offset = 2
        granted_qos = bytearray()
        retained_to_send: list[tuple[str, bytes, int]] = []
        while offset < len(payload):
            topic, offset = read_string(payload, offset)
            requested_qos = payload[offset] & 0x03
            offset += 1
            session.subscriptions[topic] = requested_qos
            granted_qos.append(requested_qos)
            retained = self._retained.get(topic)
            if retained is not None:
                retained_to_send.append((topic, retained[0], min(requested_qos, retained[1])))

        suback_payload = packet_id + bytes(granted_qos)
        session.send(b"\x90" + encode_remaining_length(len(suback_payload)) + suback_payload)
        for topic, retained_payload, qos in retained_to_send:
            self._send_publish(session, topic, retained_payload, qos=qos, retain=True)

    def _handle_publish(self, publisher: MqttTestSession, flags: int, payload: bytes) -> None:
        retain = bool(flags & 0x01)
        publish_qos = (flags >> 1) & 0x03
        topic, offset = read_string(payload, 0)
        packet_id = None
        if publish_qos > 0:
            packet_id = payload[offset : offset + 2]
            offset += 2
        message = payload[offset:]

        if retain:
            self._retained[topic] = (message, publish_qos)
        if packet_id is not None:
            publisher.send(b"\x40\x02" + packet_id)

        with self._lock:
            subscribers = list(self._sessions)
        for session in subscribers:
            subscribed_qos = session.subscriptions.get(topic)
            if subscribed_qos is None:
                continue
            self._send_publish(session, topic, message, qos=min(subscribed_qos, publish_qos), retain=retain)

    def _send_publish(self, session: MqttTestSession, topic: str, payload: bytes, qos: int, retain: bool) -> None:
        flags = (qos << 1) | int(retain)
        variable_header = encode_string(topic)
        if qos > 0:
            variable_header += session.alloc_packet_id().to_bytes(2, "big")
        packet_payload = variable_header + payload
        session.send(bytes([0x30 | flags]) + encode_remaining_length(len(packet_payload)) + packet_payload)


def wait_for_event(event: threading.Event, timeout_s: float = 5.0) -> None:
    assert event.wait(timeout_s), "timed out waiting for MQTT loopback event"


def test_gateway_client_and_simulator_exchange_messages_through_mqtt_broker():
    broker = MqttTestBroker()
    broker.start()
    observer = LoopbackObserver(expected_channel=7)
    logs: list[str] = []
    simulator = MqttDeviceSimulator(
        SimulatorConfig(host=broker.host, port=broker.port, device_id="esp32_001", telemetry_period_s=0.05),
        on_log=logs.append,
    )
    simulator_thread = threading.Thread(target=simulator.run_forever, name="test-mqtt-simulator", daemon=True)
    client = MqttGatewayClient(
        broker.host,
        broker.port,
        "esp32_001",
        on_connected=observer.on_connected,
        on_status=observer.on_status,
        on_telemetry=observer.on_telemetry,
        on_ack=observer.on_ack,
        on_log=logs.append,
    )

    try:
        simulator_thread.start()
        client.connect()
        wait_for_event(observer.connected_event)
        wait_for_event(observer.online_event)
        wait_for_event(observer.telemetry_event)

        client.publish_channel_set("cmd_test", 7)
        wait_for_event(observer.ack_event)
        assert wait_until(lambda: observer.result.telemetry_after_command_channel == 7, timeout_s=5.0)

        simulator.stop()
        simulator_thread.join(timeout=5.0)
        wait_for_event(observer.offline_event)

        assert observer.result.passed()
        assert observer.result.telemetry_after_command_channel == 7
        assert any("TX gateway/esp32_001/cmd/channel/set" in message for message in logs)
        assert any("RX gateway/esp32_001/cmd/ack" in message for message in logs)
        assert any("RX gateway/esp32_001/telemetry" in message for message in logs)
    finally:
        simulator.stop()
        simulator_thread.join(timeout=1.0)
        client.disconnect()
        broker.stop()
