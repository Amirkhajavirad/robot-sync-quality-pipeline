"""Read MCAP files recorded with protobuf messages.

The mcap libraries are optional: they are imported only when a file is read, so
the rest of robosync works without them.  Install with:  pip install -e ".[mcap]"
"""

from collections.abc import Iterator
from pathlib import Path

from robosync.real import (
    DEFAULT_CAMERA_TOPIC,
    DEFAULT_EVENTS_TOPIC,
    DEFAULT_JOINT_TOPIC,
    RawMessage,
    RealRecording,
    build_recording,
)

NS_PER_S = 1_000_000_000


def _import_mcap():
    try:
        from mcap.reader import make_reader
        from mcap_protobuf.decoder import DecoderFactory
    except ImportError as exc:
        raise ImportError(
            'reading MCAP files needs extra packages: pip install -e ".[mcap]"'
        ) from exc
    return make_reader, DecoderFactory


def payload_time_ns(message) -> int | None:
    """The message's own `timestamp` field in ns, or None if it has none."""
    try:
        if "timestamp" not in message.DESCRIPTOR.fields_by_name:
            return None
        stamp = message.timestamp
        if stamp.seconds == 0 and stamp.nanos == 0:
            return None
        return stamp.seconds * NS_PER_S + stamp.nanos
    except AttributeError:
        # the field exists but is not a seconds/nanos Timestamp
        return None


def joint_positions(message) -> tuple[float, ...]:
    """Joint positions of a state message, or () if the message has none."""
    try:
        return tuple(float(v) for v in message.joint_positions)
    except (AttributeError, TypeError):
        return ()


def event_label(message) -> str:
    """A readable name for an event message, or "" if we cannot find one."""
    try:
        for field in ("name", "type", "event_type", "event"):
            descriptor = message.DESCRIPTOR.fields_by_name.get(field)
            if descriptor is None:
                continue
            value = getattr(message, field)
            if descriptor.enum_type is not None:
                return descriptor.enum_type.values_by_number[value].name
            if isinstance(value, str) and value:
                return value
    except (AttributeError, KeyError):
        pass
    return ""


def read_messages(
    path,
    topics,
    joint_topic: str = DEFAULT_JOINT_TOPIC,
    events_topic: str = DEFAULT_EVENTS_TOPIC,
) -> Iterator[RawMessage]:
    """Yield the chosen topics of an MCAP file, sorted by log_time."""
    make_reader, DecoderFactory = _import_mcap()
    with open(path, "rb") as f:
        reader = make_reader(f, decoder_factories=[DecoderFactory()])
        for _schema, channel, message, decoded in reader.iter_decoded_messages(
            topics=list(topics), log_time_order=True
        ):
            topic = channel.topic
            yield RawMessage(
                topic=topic,
                log_ns=message.log_time,
                payload_ns=payload_time_ns(decoded),
                positions=joint_positions(decoded) if topic == joint_topic else (),
                label=event_label(decoded) if topic == events_topic else "",
            )


def load_mcap(
    path,
    episode_id: str | None = None,
    joint_topic: str = DEFAULT_JOINT_TOPIC,
    camera_topic: str = DEFAULT_CAMERA_TOPIC,
    events_topic: str = DEFAULT_EVENTS_TOPIC,
) -> RealRecording:
    """Load one MCAP episode: one joint topic, one camera topic, the events."""
    messages = read_messages(
        path,
        topics=[joint_topic, camera_topic, events_topic],
        joint_topic=joint_topic,
        events_topic=events_topic,
    )
    return build_recording(
        episode_id or Path(path).stem,
        messages,
        joint_topic=joint_topic,
        camera_topic=camera_topic,
        events_topic=events_topic,
    )