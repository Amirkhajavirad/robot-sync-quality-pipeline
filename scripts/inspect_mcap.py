"""Print a structural report of one MCAP episode.

Usage:  python scripts/inspect_mcap.py path/to/episode.mcap
"""
import argparse
import statistics
from collections import defaultdict

from mcap.reader import make_reader
from mcap_protobuf.decoder import DecoderFactory

NS_PER_S = 1_000_000_000
NS_PER_MS = 1_000_000


def payload_time_ns(message):
    """The message's own `timestamp` field in ns, or None if it has none."""
    try:
        if "timestamp" not in message.DESCRIPTOR.fields_by_name:
            return None
        ts = message.timestamp
        if ts.seconds == 0 and ts.nanos == 0:
            return None
        return ts.seconds * NS_PER_S + ts.nanos
    except AttributeError:
        return None


def inspect(path):
    log_times = defaultdict(list)    # topic -> log_time in ns, in file order
    offsets = defaultdict(list)      # topic -> log_time minus payload time, ns
    schema_of = {}

    with open(path, "rb") as f:
        reader = make_reader(f, decoder_factories=[DecoderFactory()])
        for schema, channel, message, decoded in reader.iter_decoded_messages(
            log_time_order=False
        ):
            topic = channel.topic
            schema_of[topic] = schema.name if schema else "?"
            log_times[topic].append(message.log_time)
            stamp = payload_time_ns(decoded)
            if stamp is not None:
                offsets[topic].append(message.log_time - stamp)

    for topic in sorted(log_times):
        lts = log_times[topic]
        print(f"\n{topic}  [{schema_of[topic]}]")
        print(f"  messages           : {len(lts)}")
        if len(lts) < 2:
            continue
        span_s = (max(lts) - min(lts)) / NS_PER_S
        gaps = [b - a for a, b in zip(lts, lts[1:])]
        backward = sum(1 for g in gaps if g < 0)
        duplicates = len(lts) - len(set(lts))
        rate = (len(lts) - 1) / span_s if span_s > 0 else float("nan")
        print(f"  span / rate        : {span_s:.2f} s, {rate:.1f} Hz")
        print(
            f"  gap median / max   : {statistics.median(gaps) / NS_PER_MS:.2f} ms"
            f" / {max(gaps) / NS_PER_MS:.2f} ms"
        )
        ratio = max(gaps) / statistics.median(gaps) if statistics.median(gaps) > 0 else float("nan")
        print(f"  max gap / median   : {ratio:.1f}x")    
        print(f"  backward steps     : {backward}")
        print(f"  duplicate log_time : {duplicates}")
        if offsets[topic]:
            off = offsets[topic]
            print(
                f"  log - payload      : median {statistics.median(off) / NS_PER_MS:.2f} ms,"
                f" min {min(off) / NS_PER_MS:.2f} ms, max {max(off) / NS_PER_MS:.2f} ms"
            )
        else:
            print("  log - payload      : (messages have no timestamp field)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    args = parser.parse_args()
    inspect(args.path)


if __name__ == "__main__":
    main()