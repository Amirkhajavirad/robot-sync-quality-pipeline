"""Show the first messages of every topic with log_time and payload time as dates.

Usage:  python scripts/inspect_times.py path/to/episode.mcap
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone

from mcap.reader import make_reader
from mcap_protobuf.decoder import DecoderFactory

from inspect_mcap import payload_time_ns   # lives in the same folder


def as_date(ns):
    try:
        return datetime.fromtimestamp(ns / 1e9, tz=timezone.utc).isoformat(
            timespec="milliseconds"
        )
    except (OverflowError, OSError, ValueError):
        return "n/a"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    args = parser.parse_args()

    shown = defaultdict(int)
    with open(args.path, "rb") as f:
        reader = make_reader(f, decoder_factories=[DecoderFactory()])
        for schema, channel, message, decoded in reader.iter_decoded_messages(
            log_time_order=False
        ):
            topic = channel.topic
            if shown[topic] >= 2:
                continue
            shown[topic] += 1
            payload = payload_time_ns(decoded)
            print(f"{topic}")
            print(f"  log_time : {message.log_time}  {as_date(message.log_time)}")
            if payload is None:
                print("  payload  : (none)")
            else:
                print(f"  payload  : {payload}  {as_date(payload)}")


if __name__ == "__main__":
    main()