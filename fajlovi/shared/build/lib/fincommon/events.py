"""Asinhroni događaji preko RabbitMQ (topic exchange ``fincomposer.events``).

Ako RABBITMQ_URL nije postavljen (npr. unit testovi), publisher cuva događaje u memoriji.
Neuspešno obradjene poruke idu u dead-letter red ``<queue>.dlq``.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Callable, Iterable, Optional

log = logging.getLogger("fincommon.events")

EXCHANGE = "fincomposer.events"
DLX = "fincomposer.dlx"


def make_event(event_type: str, payload: dict) -> dict:
    return {
        "event_id": uuid.uuid4().hex,
        "type": event_type,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "payload": payload,
    }


def declare_queue(channel, queue: str, routing_keys: Iterable[str]) -> None:  # pragma: no cover
    """Deklarise trajni red sa dead-letter redom; isti argumenti za publisher i consumer."""
    channel.exchange_declare(EXCHANGE, exchange_type="topic", durable=True)
    channel.exchange_declare(DLX, exchange_type="direct", durable=True)
    dlq = f"{queue}.dlq"
    channel.queue_declare(dlq, durable=True)
    channel.queue_bind(dlq, DLX, routing_key=dlq)
    channel.queue_declare(queue, durable=True, arguments={
        "x-dead-letter-exchange": DLX, "x-dead-letter-routing-key": dlq})
    for rk in routing_keys:
        channel.queue_bind(queue, EXCHANGE, routing_key=rk)


class EventPublisher:
    def __init__(self, url: Optional[str] = None, declare: Optional[dict] = None):
        """declare: {ime_reda: [routing_key, ...]} - redovi koje publisher unapred kreira
        da se poruke ne bi izgubile ako consumer još nije pokrenut."""
        self.declare = declare or {}
        self.url = url if url is not None else os.getenv("RABBITMQ_URL", "")
        self._conn = None
        self._channel = None
        self._lock = threading.Lock()
        self.sent: list[dict] = []  # koristi se kada broker nije konfigurisan

    @property
    def enabled(self) -> bool:
        return bool(self.url)

    def _connect(self):  # pragma: no cover - zahteva broker
        import pika
        params = pika.URLParameters(self.url)
        params.heartbeat = 0
        params.connection_attempts = 3
        params.retry_delay = 2
        self._conn = pika.BlockingConnection(params)
        self._channel = self._conn.channel()
        self._channel.exchange_declare(EXCHANGE, exchange_type="topic", durable=True)
        for queue, keys in self.declare.items():
            declare_queue(self._channel, queue, keys)
        self._channel.confirm_delivery()

    def _reset(self):  # pragma: no cover
        try:
            if self._conn and self._conn.is_open:
                self._conn.close()
        except Exception:
            pass
        self._conn = None
        self._channel = None

    def publish(self, routing_key: str, payload: dict, event: Optional[dict] = None) -> dict:
        event = event or make_event(routing_key, payload)
        if not self.enabled:
            self.sent.append({"routing_key": routing_key, **event})
            return event
        import pika  # pragma: no cover
        body = json.dumps(event).encode()  # pragma: no cover
        with self._lock:  # pragma: no cover
            last_exc = None
            for attempt in range(3):
                try:
                    if self._channel is None or not self._channel.is_open:
                        self._connect()
                    self._channel.basic_publish(
                        exchange=EXCHANGE, routing_key=routing_key, body=body,
                        properties=pika.BasicProperties(delivery_mode=2, content_type="application/json",
                                                        message_id=event["event_id"]),
                    )
                    return event
                except Exception as exc:
                    last_exc = exc
                    log.warning("Slanje događaja %s nije uspelo (pokušaj %s): %s", routing_key, attempt + 1, exc)
                    self._reset()
                    time.sleep(0.5 * (attempt + 1))
            raise RuntimeError(f"Događaj nije poslat: {last_exc}")

    def close(self):  # pragma: no cover
        with self._lock:
            self._reset()


class EventConsumer(threading.Thread):  # pragma: no cover - testira se integraciono
    """Pozadinski consumer koji se automatski ponovo povezuje na broker."""

    def __init__(self, queue: str, routing_keys: Iterable[str], handler: Callable[[dict], None],
                 url: Optional[str] = None, prefetch: int = 20):
        super().__init__(daemon=True, name=f"consumer-{queue}")
        self.queue = queue
        self.routing_keys = list(routing_keys)
        self.handler = handler
        self.url = url if url is not None else os.getenv("RABBITMQ_URL", "")
        self.prefetch = prefetch
        self._stop_flag = threading.Event()
        self._conn = None
        self._channel = None
        self.processed = 0

    def _on_message(self, channel, method, properties, body):
        try:
            event = json.loads(body)
            self.handler(event)
            channel.basic_ack(method.delivery_tag)
            self.processed += 1
        except Exception:
            log.exception("Obrada poruke iz %s nije uspela, saljem u DLQ", self.queue)
            channel.basic_nack(method.delivery_tag, requeue=False)

    def run(self):
        if not self.url:
            log.info("RABBITMQ_URL nije postavljen, consumer %s nije pokrenut", self.queue)
            return
        import pika
        backoff = 1
        while not self._stop_flag.is_set():
            try:
                params = pika.URLParameters(self.url)
                params.heartbeat = 30
                self._conn = pika.BlockingConnection(params)
                ch = self._conn.channel()
                self._channel = ch
                declare_queue(ch, self.queue, self.routing_keys)
                ch.basic_qos(prefetch_count=self.prefetch)
                ch.basic_consume(self.queue, self._on_message)
                log.info("Consumer %s povezan (%s)", self.queue, self.routing_keys)
                backoff = 1
                ch.start_consuming()
            except Exception as exc:
                if self._stop_flag.is_set():
                    break
                log.warning("Consumer %s izgubio vezu: %s; novi pokušaj za %ss", self.queue, exc, backoff)
                time.sleep(backoff)
                backoff = min(backoff * 2, 30)

    def stop(self):
        self._stop_flag.set()
        try:
            if self._conn and self._conn.is_open:
                self._conn.add_callback_threadsafe(self._channel.stop_consuming)
        except Exception:
            pass
