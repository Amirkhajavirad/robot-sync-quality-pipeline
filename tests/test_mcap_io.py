from types import SimpleNamespace

from robosync.mcap_io import event_label, joint_positions, payload_time_ns


def proto(fields, **values):
    """A stand-in for a protobuf message: has DESCRIPTOR.fields_by_name and attributes."""
    return SimpleNamespace(DESCRIPTOR=SimpleNamespace(fields_by_name=fields), **values)


def test_payload_time_combines_seconds_and_nanos():
    message = proto({"timestamp": None}, timestamp=SimpleNamespace(seconds=2, nanos=500))
    assert payload_time_ns(message) == 2_000_000_500


def test_payload_time_is_none_for_an_empty_timestamp():
    message = proto({"timestamp": None}, timestamp=SimpleNamespace(seconds=0, nanos=0))
    assert payload_time_ns(message) is None


def test_payload_time_is_none_without_a_timestamp_field():
    assert payload_time_ns(proto({})) is None


def test_payload_time_is_none_when_the_field_is_not_a_timestamp():
    message = proto({"timestamp": None}, timestamp=12345)  # a plain integer
    assert payload_time_ns(message) is None


def test_joint_positions_become_a_tuple_of_floats():
    assert joint_positions(SimpleNamespace(joint_positions=[1, 2.5])) == (1.0, 2.5)


def test_joint_positions_are_empty_when_the_message_has_none():
    assert joint_positions(SimpleNamespace()) == ()


def test_event_label_reads_a_string_field():
    message = proto({"name": SimpleNamespace(enum_type=None)}, name="grasp")
    assert event_label(message) == "grasp"


def test_event_label_reads_an_enum_field():
    enum_type = SimpleNamespace(values_by_number={3: SimpleNamespace(name="TASK_END")})
    message = proto({"type": SimpleNamespace(enum_type=enum_type)}, type=3)
    assert event_label(message) == "TASK_END"


def test_event_label_is_empty_when_nothing_matches():
    assert event_label(proto({"other": None}, other=1)) == ""

